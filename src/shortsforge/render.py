"""Render plan (ffmpeg commands, not executed) and the upload pack."""

from __future__ import annotations

import shlex

from .planner import ProductionPlan

RESOLUTIONS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def ffmpeg_plan(plan: ProductionPlan, burn_subtitles: bool = True) -> list[str]:
    """Return the ffmpeg commands a creator/agent would run once clips exist.

    Nothing here is executed; the plan assumes generated clips are saved as
    ``clips/scene-01.mp4`` ... and voice files as ``voice/scene-01-<speaker>.wav``.
    """
    width, height = RESOLUTIONS.get(plan.project.aspect_ratio, (1080, 1920))
    commands: list[str] = []
    for planned in plan.scenes:
        n = planned.index + 1
        commands.append(
            "ffmpeg -y "
            f"-i clips/scene-{n:02d}.mp4 "
            f"-vf \"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps=30\" "
            f"-t {planned.scene.duration:.2f} -an work/scene-{n:02d}.mp4"
        )
    concat_list = "\\n".join(f"file 'work/scene-{s.index + 1:02d}.mp4'" for s in plan.scenes)
    commands.append(f"printf '{concat_list}\\n' > work/concat.txt")
    commands.append(
        "ffmpeg -y -f concat -safe 0 -i work/concat.txt -c copy work/video-only.mp4"
    )
    voice_inputs = " ".join(
        f"-i voice/scene-{s.index + 1:02d}-{s.scene.speaker}.wav" for s in plan.scenes
    )
    n_voice = len(plan.scenes)
    commands.append(
        f"ffmpeg -y {voice_inputs} "
        f"-filter_complex \"concat=n={n_voice}:v=0:a=1[a]\" -map \"[a]\" work/voice.wav"
    )
    subtitle_filter = ",subtitles=subtitles.srt" if burn_subtitles else ""
    commands.append(
        "ffmpeg -y -i work/video-only.mp4 -i work/voice.wav "
        f"-vf \"null{subtitle_filter}\" -map 0:v -map 1:a "
        "-c:v libx264 -pix_fmt yuv420p -c:a aac -shortest final-short.mp4"
    )
    return commands


def upload_pack(plan: ProductionPlan) -> dict[str, object]:
    project = plan.project
    hook = project.hook or (project.scenes[0].narration if project.scenes else project.title)
    if project.language == "hi":
        description = (
            f"{hook}\n\n"
            "Poori kahani video mein dekho. Aisi hi roz ki trending kahani ke liye "
            "channel ko subscribe karo.\n\n"
            "Note: Yeh video AI ki madad se banaya gaya hai."
        )
        pinned = "Aapko kahani ka sabse mazedaar hissa kaunsa laga? Comment mein batao!"
        hashtags = ["#shorts", "#hindi", "#kahani", "#trending", "#aivideo"]
    elif project.language == "od":
        description = (
            f"{hook}\n\n"
            "Pura kahani video re dekha. Emiti pratidina kahani pai channel subscribe kara.\n\n"
            "Note: Ei video AI sahayata re tairi."
        )
        pinned = "Kahani ra sabuthu majaa ansha konta lagila? Comment re lekha!"
        hashtags = ["#shorts", "#odia", "#kahani", "#trending", "#aivideo"]
    else:
        description = (
            f"{hook}\n\n"
            "Watch the full story in the video. Subscribe for a new trending "
            "story every day.\n\n"
            "Note: This video was made with AI assistance."
        )
        pinned = "Which part of the story did you like most? Tell us in the comments!"
        hashtags = ["#shorts", "#story", "#trending", "#aivideo"]
    return {
        "title": project.title,
        "description": description,
        "hashtags": hashtags,
        "pinned_comment": pinned,
        "ai_disclosure": "AI-generated / AI-assisted content",
    }


def upload_pack_markdown(plan: ProductionPlan) -> str:
    pack = upload_pack(plan)
    hashtags = " ".join(pack["hashtags"])  # type: ignore[arg-type]
    return (
        f"# Upload pack: {pack['title']}\n\n"
        f"## Title\n{pack['title']}\n\n"
        f"## Description\n{pack['description']}\n\n{hashtags}\n\n"
        f"## Pinned comment\n{pack['pinned_comment']}\n\n"
        f"## Disclosure\n{pack['ai_disclosure']}\n"
    )


def shell_join(commands: list[str]) -> str:
    return "\n".join(commands) + "\n"


__all__ = ["ffmpeg_plan", "upload_pack", "upload_pack_markdown", "shell_join", "shlex"]
