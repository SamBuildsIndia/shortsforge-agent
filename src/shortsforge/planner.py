"""Scene planner: narration timing, validation, and narration splitting."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .models import (
    ACCEPTED_MOTION_TYPES,
    REJECTED_MOTION_TYPES,
    SUPPORTED_LANGUAGES,
    WORDS_PER_MINUTE,
    Issue,
    Project,
    Scene,
)

_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")


def count_words(text: str) -> int:
    return len([w for w in re.split(r"\s+", text.strip()) if w])


def estimate_narration_seconds(text: str, language: str = "hi", rate: float = 1.0) -> float:
    """Estimate spoken duration from a words-per-minute model + pauses."""
    words = count_words(text)
    if words == 0:
        return 0.0
    wpm = WORDS_PER_MINUTE.get(language, 140.0) * max(rate, 0.1)
    seconds = words / wpm * 60.0
    # Small pauses at sentence ends and commas.
    seconds += 0.35 * len(re.findall(r"[.!?।]", text))
    seconds += 0.15 * len(re.findall(r"[,;:]", text))
    return round(seconds, 2)


def split_narration(text: str, language: str, max_seconds: float, rate: float = 1.0) -> list[str]:
    """Split long narration into chunks that each fit ``max_seconds``."""
    text = " ".join(text.split())
    if not text:
        return []
    if estimate_narration_seconds(text, language, rate) <= max_seconds:
        return [text]

    wpm = WORDS_PER_MINUTE.get(language, 140.0) * max(rate, 0.1)
    max_words = max(3, int(max_seconds / 60.0 * wpm))

    chunks: list[str] = []
    current: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        words = sentence.split()
        while len(words) > max_words:
            head, words = words[:max_words], words[max_words:]
            if current:
                chunks.append(" ".join(current))
                current = []
            chunks.append(" ".join(head))
        if current and len(current) + len(words) > max_words:
            chunks.append(" ".join(current))
            current = []
        current.extend(words)
    if current:
        chunks.append(" ".join(current))
    return chunks


@dataclass
class PlannedScene:
    index: int
    scene: Scene
    estimated_seconds: float
    start: float
    end: float
    narration_chunks: list[str] = field(default_factory=list)


@dataclass
class ProductionPlan:
    project: Project
    scenes: list[PlannedScene]
    issues: list[Issue]

    @property
    def total_seconds(self) -> float:
        return round(sum(s.scene.duration for s in self.scenes), 2)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_project(project: Project) -> list[Issue]:
    issues: list[Issue] = []
    if project.language not in SUPPORTED_LANGUAGES:
        issues.append(
            Issue("error", -1, f"language '{project.language}' not supported; use hi, od or en")
        )
    if not project.scenes:
        issues.append(Issue("error", -1, "project has no scenes"))
    if not project.hook:
        issues.append(
            Issue("warning", -1, "no hook line set; Shorts live or die in the first 3 seconds")
        )
    if not project.characters:
        issues.append(
            Issue(
                "warning",
                -1,
                "no locked character sheet; character consistency across clips will drift",
            )
        )

    for i, scene in enumerate(project.scenes):
        if not scene.narration.strip():
            issues.append(Issue("error", i, "narration is empty"))
        if not scene.visual.strip():
            issues.append(Issue("error", i, "visual prompt is empty"))
        if scene.duration <= 0:
            issues.append(Issue("error", i, "duration must be positive"))
        motion = scene.motion.strip().lower()
        if motion in REJECTED_MOTION_TYPES:
            issues.append(
                Issue(
                    "error",
                    i,
                    f"motion '{scene.motion}' is not true motion; "
                    "poster zooms and slideshows are rejected by design",
                )
            )
        elif motion not in ACCEPTED_MOTION_TYPES:
            issues.append(
                Issue(
                    "warning",
                    i,
                    f"motion '{scene.motion}' is unknown; "
                    f"use one of {sorted(ACCEPTED_MOTION_TYPES)}",
                )
            )
        speaker = project.speaker_for(scene)
        est = estimate_narration_seconds(scene.narration, project.language, speaker.rate)
        if scene.duration > 0 and est > scene.duration * 1.15:
            issues.append(
                Issue(
                    "warning",
                    i,
                    f"narration needs ~{est:.1f}s but scene is {scene.duration:.1f}s; "
                    "shorten the line or split the scene",
                )
            )
        elif scene.duration > 0 and 0 < est < scene.duration * 0.45:
            issues.append(
                Issue(
                    "warning",
                    i,
                    f"narration only fills ~{est:.1f}s of a {scene.duration:.1f}s scene; "
                    "dead air risk",
                )
            )
    total = sum(s.duration for s in project.scenes)
    if total > 60:
        issues.append(
            Issue("warning", -1, f"total runtime {total:.0f}s exceeds the 60s Shorts sweet spot")
        )
    return issues


def plan_project(project: Project) -> ProductionPlan:
    issues = validate_project(project)
    planned: list[PlannedScene] = []
    cursor = 0.0
    for i, scene in enumerate(project.scenes):
        speaker = project.speaker_for(scene)
        est = estimate_narration_seconds(scene.narration, project.language, speaker.rate)
        chunks = split_narration(scene.narration, project.language, scene.duration, speaker.rate)
        planned.append(
            PlannedScene(
                index=i,
                scene=scene,
                estimated_seconds=est,
                start=round(cursor, 2),
                end=round(cursor + scene.duration, 2),
                narration_chunks=chunks,
            )
        )
        cursor += scene.duration
    return ProductionPlan(project=project, scenes=planned, issues=issues)


def clips_needed(duration: float, clip_seconds: float) -> int:
    return max(1, math.ceil(duration / clip_seconds)) if duration > 0 else 0
