"""Load a project from JSON or Markdown.

Markdown format (simple, human/agent friendly)::

    # My Title
    language: hi
    style: glossy 3d toon
    hook: Pehle 3 second mein hook line
    character: Golu | 10 saal ka ladka, badi aankhen | laal hoodie

    ## Scene 1
    narration: ...
    visual: ...
    duration: 8
    speaker: narrator
    motion: true-motion
    camera: slow push-in
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import Character, Project, Scene, Speaker


def load_project(path: str | Path) -> Project:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        return project_from_dict(json.loads(text))
    if p.suffix.lower() in {".md", ".markdown", ".txt"}:
        return project_from_markdown(text)
    raise ValueError(f"Unsupported project file type: {p.suffix} (use .json or .md)")


def project_from_dict(data: dict) -> Project:
    scenes = [
        Scene(
            narration=str(s.get("narration", "")),
            visual=str(s.get("visual", "")),
            duration=float(s.get("duration", 8.0)),
            speaker=str(s.get("speaker", "narrator")),
            motion=str(s.get("motion", "true-motion")),
            camera=str(s.get("camera", "")),
            id=str(s.get("id", "")),
        )
        for s in data.get("scenes", [])
    ]
    characters = [
        Character(
            name=str(c["name"]),
            description=str(c.get("description", "")),
            wardrobe=str(c.get("wardrobe", "")),
            negative=str(c.get("negative", Character.__dataclass_fields__["negative"].default)),
        )
        for c in data.get("characters", [])
    ]
    speakers = {
        sid: Speaker(
            id=sid,
            voice=str(cfg.get("voice", "mock-default")),
            language=str(cfg.get("language", data.get("language", "hi"))),
            rate=float(cfg.get("rate", 1.0)),
            pitch=float(cfg.get("pitch", 1.0)),
        )
        for sid, cfg in (data.get("speakers") or {}).items()
    }
    return Project(
        title=str(data.get("title", "Untitled Short")),
        language=str(data.get("language", "hi")),
        style=str(data.get("style", "glossy 3d toon")),
        scenes=scenes,
        characters=characters,
        speakers=speakers,
        aspect_ratio=str(data.get("aspect_ratio", "9:16")),
        hook=str(data.get("hook", "")),
    )


def project_from_markdown(text: str) -> Project:
    title = "Untitled Short"
    meta: dict[str, str] = {}
    characters: list[Character] = []
    scenes: list[Scene] = []
    current: dict[str, str] | None = None

    def flush() -> None:
        nonlocal current
        if current is not None:
            scenes.append(
                Scene(
                    narration=current.get("narration", ""),
                    visual=current.get("visual", ""),
                    duration=float(current.get("duration", "8") or 8),
                    speaker=current.get("speaker", "narrator"),
                    motion=current.get("motion", "true-motion"),
                    camera=current.get("camera", ""),
                )
            )
            current = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            flush()
            current = {}
            continue
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if current is not None:
            current[key] = value
        elif key == "character":
            parts = [p.strip() for p in value.split("|")]
            characters.append(
                Character(
                    name=parts[0] if parts else "Character",
                    description=parts[1] if len(parts) > 1 else "",
                    wardrobe=parts[2] if len(parts) > 2 else "",
                )
            )
        else:
            meta[key] = value
    flush()

    return Project(
        title=title,
        language=meta.get("language", "hi"),
        style=meta.get("style", "glossy 3d toon"),
        scenes=scenes,
        characters=characters,
        aspect_ratio=meta.get("aspect_ratio", "9:16"),
        hook=meta.get("hook", ""),
    )
