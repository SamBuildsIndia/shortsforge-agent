"""Subtitle generation: SRT + WebVTT with estimated word-level timing."""

from __future__ import annotations

from dataclasses import dataclass

from .planner import ProductionPlan


@dataclass
class WordTiming:
    word: str
    start: float
    end: float


@dataclass
class Cue:
    index: int
    start: float
    end: float
    text: str
    words: list[WordTiming]


def word_timings(text: str, start: float, duration: float) -> list[WordTiming]:
    """Distribute duration across words, weighted by word length."""
    words = text.split()
    if not words or duration <= 0:
        return []
    weights = [max(len(w), 2) for w in words]
    total = float(sum(weights))
    timings: list[WordTiming] = []
    cursor = start
    for word, weight in zip(words, weights):
        span = duration * weight / total
        timings.append(WordTiming(word=word, start=round(cursor, 3), end=round(cursor + span, 3)))
        cursor += span
    return timings


def build_cues(plan: ProductionPlan, max_words_per_cue: int = 6, max_chars: int = 42) -> list[Cue]:
    cues: list[Cue] = []
    for planned in plan.scenes:
        duration = max(planned.estimated_seconds, 0.5)
        timings = word_timings(planned.scene.narration, planned.start, duration)
        group: list[WordTiming] = []

        def flush() -> None:
            if group:
                cues.append(
                    Cue(
                        index=len(cues) + 1,
                        start=group[0].start,
                        end=group[-1].end,
                        text=" ".join(w.word for w in group),
                        words=list(group),
                    )
                )
                group.clear()

        for timing in timings:
            candidate = " ".join([w.word for w in group] + [timing.word])
            if group and (len(group) >= max_words_per_cue or len(candidate) > max_chars):
                flush()
            group.append(timing)
        flush()
    return cues


def _timestamp(seconds: float, sep: str) -> str:
    ms_total = int(round(seconds * 1000))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def to_srt(cues: list[Cue]) -> str:
    blocks = [
        f"{cue.index}\n{_timestamp(cue.start, ',')} --> {_timestamp(cue.end, ',')}\n{cue.text}"
        for cue in cues
    ]
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def to_vtt(cues: list[Cue]) -> str:
    blocks = [
        f"{_timestamp(cue.start, '.')} --> {_timestamp(cue.end, '.')}\n{cue.text}" for cue in cues
    ]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + ("\n" if blocks else "")
