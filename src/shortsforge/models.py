"""Core data models for a ShortsForge project."""

from __future__ import annotations

from dataclasses import dataclass, field

SUPPORTED_LANGUAGES = ("hi", "od", "en")

# Narration pace (words per minute) used for duration estimation.
# Hindi/Odia narration for Shorts is usually delivered a little slower
# than conversational English so every word lands clearly.
WORDS_PER_MINUTE: dict[str, float] = {"hi": 130.0, "od": 125.0, "en": 150.0}

# Scene motion types that are NOT true motion. A poster zoom or a
# slideshow of stills must never be planned as an animated scene.
REJECTED_MOTION_TYPES = frozenset(
    {"poster", "poster-zoom", "slideshow", "static", "still", "photo-zoom", "ken-burns"}
)
ACCEPTED_MOTION_TYPES = frozenset(
    {"true-motion", "animation", "live-action", "gameplay", "screen-recording"}
)


@dataclass
class Character:
    """A locked character sheet, injected into every scene prompt."""

    name: str
    description: str
    wardrobe: str = ""
    negative: str = "no character redesign, no outfit change, no extra characters"

    def prompt_block(self) -> str:
        parts = [f"Character {self.name}: {self.description}"]
        if self.wardrobe:
            parts.append(f"Wardrobe (locked): {self.wardrobe}")
        if self.negative:
            parts.append(f"Avoid: {self.negative}")
        return ". ".join(parts)


@dataclass
class Speaker:
    """Per-speaker voice configuration."""

    id: str
    voice: str = "mock-default"
    language: str = "hi"
    rate: float = 1.0  # speaking-rate multiplier
    pitch: float = 1.0


@dataclass
class Scene:
    narration: str
    visual: str
    duration: float = 8.0  # planned seconds on screen
    speaker: str = "narrator"
    motion: str = "true-motion"
    camera: str = ""
    id: str = ""


@dataclass
class Project:
    title: str
    language: str = "hi"
    style: str = "glossy 3d toon"
    scenes: list[Scene] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    speakers: dict[str, Speaker] = field(default_factory=dict)
    aspect_ratio: str = "9:16"
    hook: str = ""

    def speaker_for(self, scene: Scene) -> Speaker:
        if scene.speaker in self.speakers:
            return self.speakers[scene.speaker]
        return Speaker(id=scene.speaker, language=self.language)


@dataclass
class Issue:
    level: str  # "error" | "warning"
    scene_index: int  # -1 for project-level issues
    message: str

    def __str__(self) -> str:
        where = "project" if self.scene_index < 0 else f"scene {self.scene_index + 1}"
        return f"[{self.level}] {where}: {self.message}"
