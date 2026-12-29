"""ShortsForge command line interface.

Commands:
  validate   check a project file (exit 1 on errors)
  plan       full production plan -> plan.json, subtitles, voice manifest,
             report, upload pack, ffmpeg plan
  subtitles  write SRT + WebVTT only
  quota      provider clip/credit planning
  report     Markdown (+ HTML) production report
  web        web dashboard + JSON API (http://127.0.0.1:8765/)
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .loader import load_project
from .planner import plan_project
from .providers import PROVIDERS, build_all_prompts, quota_plan
from .render import ffmpeg_plan, shell_join, upload_pack_markdown
from .report import report_html, report_markdown
from .subtitles import build_cues, to_srt, to_vtt
from .voice import MockTTSAdapter


def _load_plan(path: str):
    project = load_project(path)
    return plan_project(project)


def cmd_validate(args: argparse.Namespace) -> int:
    plan = _load_plan(args.project)
    for issue in plan.issues:
        print(issue)
    print(
        f"{plan.project.title}: {len(plan.scenes)} scenes, "
        f"{plan.total_seconds:.1f}s planned, "
        f"{len(plan.errors)} error(s), {len(plan.warnings)} warning(s)"
    )
    return 1 if plan.errors else 0


def cmd_subtitles(args: argparse.Namespace) -> int:
    plan = _load_plan(args.project)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cues = build_cues(plan)
    (out / "subtitles.srt").write_text(to_srt(cues), encoding="utf-8")
    (out / "subtitles.vtt").write_text(to_vtt(cues), encoding="utf-8")
    print(f"Wrote {len(cues)} cues to {out}/subtitles.srt and {out}/subtitles.vtt")
    return 0


def cmd_quota(args: argparse.Namespace) -> int:
    plan = _load_plan(args.project)
    quota = quota_plan(plan, args.provider, args.daily_credits)
    print(f"Provider: {quota.provider.name} ({quota.provider.clip_seconds:.0f}s per clip)")
    print(f"Clips needed: {quota.clips_total}  Credits: {quota.credits_total:.0f}")
    print(f"Daily credits: {quota.daily_credits:.0f}")
    print(f"Today: {quota.clips_today} clip(s)   Later: {quota.clips_later} clip(s)")
    print(f"Days needed: {quota.days_needed if quota.days_needed else 'unknown'}")
    print(f"Per-scene clips: {quota.per_scene_clips}")
    print(f"Watermark: {quota.provider.watermark}")
    print(f"Note: {quota.provider.notes}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    plan = _load_plan(args.project)
    quota = quota_plan(plan, args.provider, args.daily_credits)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(report_markdown(plan, quota), encoding="utf-8")
    (out / "report.html").write_text(report_html(plan, quota), encoding="utf-8")
    print(f"Wrote {out}/report.md and {out}/report.html")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    plan = _load_plan(args.project)
    if plan.errors:
        for issue in plan.errors:
            print(issue, file=sys.stderr)
        print("Plan aborted: fix the errors above first.", file=sys.stderr)
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    quota = quota_plan(plan, args.provider, args.daily_credits)
    prompts = build_all_prompts(plan)

    plan_data = {
        "title": plan.project.title,
        "language": plan.project.language,
        "style": plan.project.style,
        "total_seconds": plan.total_seconds,
        "provider": quota.provider.id,
        "quota": {
            "clips_total": quota.clips_total,
            "credits_total": quota.credits_total,
            "clips_today": quota.clips_today,
            "clips_later": quota.clips_later,
            "days_needed": quota.days_needed,
            "per_scene_clips": quota.per_scene_clips,
        },
        "issues": [str(i) for i in plan.issues],
        "scenes": [
            {
                "index": s.index,
                "start": s.start,
                "end": s.end,
                "duration": s.scene.duration,
                "estimated_narration_seconds": s.estimated_seconds,
                "speaker": s.scene.speaker,
                "narration": s.scene.narration,
                "narration_chunks": s.narration_chunks,
                "visual": s.scene.visual,
                "motion": s.scene.motion,
                "generation_prompt": prompts[s.index],
            }
            for s in plan.scenes
        ],
    }
    (out / "plan.json").write_text(
        json.dumps(plan_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    cues = build_cues(plan)
    (out / "subtitles.srt").write_text(to_srt(cues), encoding="utf-8")
    (out / "subtitles.vtt").write_text(to_vtt(cues), encoding="utf-8")

    segments = MockTTSAdapter().synthesize(plan, out / "voice")
    (out / "report.md").write_text(report_markdown(plan, quota), encoding="utf-8")
    (out / "report.html").write_text(report_html(plan, quota), encoding="utf-8")
    (out / "upload-pack.md").write_text(upload_pack_markdown(plan), encoding="utf-8")
    (out / "ffmpeg-plan.txt").write_text(shell_join(ffmpeg_plan(plan)), encoding="utf-8")
    (out / "prompts.json").write_text(
        json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Plan ready in {out}/")
    print(f"  {len(plan.scenes)} scenes, {plan.total_seconds:.1f}s, {len(cues)} subtitle cues")
    print(
        f"  {quota.provider.name}: {quota.clips_total} clips, "
        f"{quota.credits_total:.0f} credits, {quota.clips_today} today / "
        f"{quota.clips_later} later"
    )
    print(f"  Voice: mock manifest with {len(segments)} segment(s) (silent WAV placeholders)")
    for warning in plan.warnings:
        print(f"  {warning}")
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    from .storage import DEFAULT_DB_PATH
    from .web import run

    run(args.host, args.port, args.db or DEFAULT_DB_PATH)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shortsforge",
        description="AI video + voice production pipeline for Hindi/Odia/English Shorts",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser, out: bool = False) -> None:
        p.add_argument("project", help="project .json or .md file")
        if out:
            p.add_argument("--out", default="out", help="output directory (default: out)")

    def add_provider(p: argparse.ArgumentParser) -> None:
        p.add_argument("--provider", default="flow-veo", choices=sorted(PROVIDERS))
        p.add_argument("--daily-credits", type=float, default=None)

    p = sub.add_parser("validate", help="validate a project file")
    add_common(p)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("plan", help="build the full production plan")
    add_common(p, out=True)
    add_provider(p)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("subtitles", help="write SRT + WebVTT subtitles")
    add_common(p, out=True)
    p.set_defaults(func=cmd_subtitles)

    p = sub.add_parser("quota", help="provider clip/credit planning")
    add_common(p)
    add_provider(p)
    p.set_defaults(func=cmd_quota)

    p = sub.add_parser("report", help="Markdown + HTML production report")
    add_common(p, out=True)
    add_provider(p)
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("web", help="run the web dashboard + JSON API")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--db", default=None, help="SQLite history database path")
    p.set_defaults(func=cmd_web)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
