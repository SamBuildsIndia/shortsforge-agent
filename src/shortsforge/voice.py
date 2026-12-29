"""Voice pipeline: TTS adapter abstraction with an offline mock adapter.

The mock adapter does NOT produce real speech. It writes a timing manifest
(and optionally a silent WAV of the right length) so the whole pipeline —
subtitles, render plan, quota — can run and be tested offline. Plug a real
provider in through :class:`CommandTTSAdapter` or your own adapter class.

Note on Odia: many TTS providers do not support Odia. Check provider
language support before promising Odia voice-over; the planner will happily
time Odia narration, but synthesis needs a provider that actually speaks it.
"""

from __future__ import annotations

import json
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from .models import Speaker
from .planner import ProductionPlan


@dataclass
class VoiceSegment:
    scene_index: int
    speaker: str
    voice: str
    language: str
    text: str
    start: float
    duration: float
    audio_file: str = ""


class TTSAdapter(Protocol):
    name: str

    def synthesize(self, plan: ProductionPlan, out_dir: Path) -> list[VoiceSegment]:
        ...


class MockTTSAdapter:
    """Offline adapter: timing manifest + optional silent WAV per scene."""

    name = "mock"

    def __init__(self, write_silent_wav: bool = True, sample_rate: int = 16000) -> None:
        self.write_silent_wav = write_silent_wav
        self.sample_rate = sample_rate

    def synthesize(self, plan: ProductionPlan, out_dir: Path) -> list[VoiceSegment]:
        out_dir.mkdir(parents=True, exist_ok=True)
        segments: list[VoiceSegment] = []
        for planned in plan.scenes:
            speaker: Speaker = plan.project.speaker_for(planned.scene)
            duration = max(planned.estimated_seconds, 0.5)
            audio_file = ""
            if self.write_silent_wav:
                wav_path = out_dir / f"scene-{planned.index + 1:02d}-{speaker.id}.wav"
                self._write_silence(wav_path, duration)
                audio_file = wav_path.name
            segments.append(
                VoiceSegment(
                    scene_index=planned.index,
                    speaker=speaker.id,
                    voice=speaker.voice,
                    language=speaker.language,
                    text=planned.scene.narration,
                    start=planned.start,
                    duration=round(duration, 2),
                    audio_file=audio_file,
                )
            )
        manifest = {
            "adapter": self.name,
            "note": "Mock timing manifest. Silent WAV files are placeholders, not speech.",
            "segments": [asdict(s) for s in segments],
        }
        (out_dir / "voice-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return segments

    def _write_silence(self, path: Path, seconds: float) -> None:
        frames = int(seconds * self.sample_rate)
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.sample_rate)
            wav.writeframes(b"\x00\x00" * frames)


class CommandTTSAdapter:
    """Stub for a real TTS provider driven by an external command.

    Example template (documented, not executed by default)::

        CommandTTSAdapter("my-tts --voice {voice} --lang {language} "
                          "--out {out} --text {text}")

    ShortsForge never runs this implicitly and never stores credentials.
    Wire it up explicitly in your own script after checking that the
    provider supports your language (especially Odia) and licence terms.
    """

    name = "command"

    def __init__(self, command_template: str) -> None:
        self.command_template = command_template

    def build_command(self, segment: VoiceSegment, out_path: Path) -> str:
        return self.command_template.format(
            voice=segment.voice,
            language=segment.language,
            out=str(out_path),
            text=segment.text,
        )

    def synthesize(self, plan: ProductionPlan, out_dir: Path) -> list[VoiceSegment]:
        raise NotImplementedError(
            "CommandTTSAdapter is a documented stub. Use build_command() and run "
            "your chosen TTS provider explicitly, or use MockTTSAdapter offline."
        )
