"""Service layer: turns request payloads into JSON-ready results.

This is the single place where the CLI's domain logic (planner, subtitles,
providers, render, report) is adapted for the web dashboard and JSON API, so
the HTTP layer stays thin and every endpoint is testable without a socket.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .loader import project_from_dict, project_from_markdown
from .models import Project
from .planner import ProductionPlan, plan_project
from .providers import PROVIDERS, build_all_prompts, quota_plan
from .render import ffmpeg_plan, upload_pack
from .report import report_markdown
from .subtitles import build_cues, to_srt, to_vtt

DEFAULT_PROVIDER = "flow-veo"


class ApiError(Exception):
    """An error that maps cleanly onto an HTTP status code."""

    def __init__(self, status: int, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {"error": {"message": self.message, "status": self.status}}
        if self.details is not None:
            body["error"]["details"] = self.details
        return body


# --------------------------------------------------------------------------
# Payload parsing
# --------------------------------------------------------------------------

def parse_payload(payload: Any) -> tuple[Project, dict[str, Any]]:
    """Accept ``{"project": {...}, ...options}``, a bare project object, or
    ``{"markdown": "..."}``. Returns the Project plus the options dict."""
    if not isinstance(payload, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    options = {k: v for k, v in payload.items() if k not in ("project", "markdown")}
    try:
        if isinstance(payload.get("markdown"), str) and payload["markdown"].strip():
            return project_from_markdown(payload["markdown"]), options
        data = payload.get("project", payload)
        if not isinstance(data, dict):
            raise ApiError(400, "'project' must be a JSON object.")
        if "scenes" in data and not isinstance(data["scenes"], list):
            raise ApiError(400, "'scenes' must be a list.")
        return project_from_dict(data), options
    except ApiError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise ApiError(400, f"Invalid project data: {exc}") from exc


def _provider_options(options: dict[str, Any]) -> tuple[str, float | None]:
    provider_id = str(options.get("provider") or DEFAULT_PROVIDER)
    if provider_id not in PROVIDERS:
        raise ApiError(
            400,
            f"Unknown provider '{provider_id}'.",
            details={"known_providers": sorted(PROVIDERS)},
        )
    daily = options.get("daily_credits")
    if daily is not None:
        try:
            daily = float(daily)
        except (TypeError, ValueError) as exc:
            raise ApiError(400, "'daily_credits' must be a number.") from exc
        if daily < 0:
            raise ApiError(400, "'daily_credits' cannot be negative.")
    return provider_id, daily


# --------------------------------------------------------------------------
# Serializers
# --------------------------------------------------------------------------

def project_to_dict(project: Project) -> dict[str, Any]:
    return {
        "title": project.title,
        "language": project.language,
        "style": project.style,
        "aspect_ratio": project.aspect_ratio,
        "hook": project.hook,
        "characters": [asdict(c) for c in project.characters],
        "speakers": {sid: asdict(s) for sid, s in project.speakers.items()},
        "scenes": [asdict(s) for s in project.scenes],
    }


def issues_to_list(plan: ProductionPlan) -> list[dict[str, Any]]:
    return [
        {"level": i.level, "scene_index": i.scene_index, "message": i.message}
        for i in plan.issues
    ]


def quota_to_dict(plan: ProductionPlan, provider_id: str, daily: float | None) -> dict[str, Any]:
    quota = quota_plan(plan, provider_id, daily)
    return {
        "provider": quota.provider.id,
        "provider_name": quota.provider.name,
        "clip_seconds": quota.provider.clip_seconds,
        "credits_per_clip": quota.provider.credits_per_clip,
        "daily_credits": quota.daily_credits,
        "clips_total": quota.clips_total,
        "credits_total": quota.credits_total,
        "clips_today": quota.clips_today,
        "clips_later": quota.clips_later,
        "days_needed": quota.days_needed,
        "per_scene_clips": quota.per_scene_clips,
        "watermark": quota.provider.watermark,
        "notes": quota.provider.notes,
    }


def providers_catalog() -> list[dict[str, Any]]:
    return [
        {
            "id": p.id,
            "name": p.name,
            "clip_seconds": p.clip_seconds,
            "credits_per_clip": p.credits_per_clip,
            "default_daily_credits": p.default_daily_credits,
            "watermark": p.watermark,
            "notes": p.notes,
        }
        for p in PROVIDERS.values()
    ]


def summary_dict(plan: ProductionPlan) -> dict[str, Any]:
    project = plan.project
    return {
        "title": project.title,
        "language": project.language,
        "style": project.style,
        "aspect_ratio": project.aspect_ratio,
        "hook": project.hook,
        "scene_count": len(plan.scenes),
        "total_seconds": plan.total_seconds,
        "ok": plan.ok,
        "error_count": len(plan.errors),
        "warning_count": len(plan.warnings),
    }


# --------------------------------------------------------------------------
# Operations (mirror the CLI commands)
# --------------------------------------------------------------------------

def validate_payload(payload: Any) -> dict[str, Any]:
    project, _ = parse_payload(payload)
    plan = plan_project(project)
    return {"summary": summary_dict(plan), "issues": issues_to_list(plan)}


def quota_payload(payload: Any) -> dict[str, Any]:
    project, options = parse_payload(payload)
    provider_id, daily = _provider_options(options)
    plan = plan_project(project)
    return {
        "summary": summary_dict(plan),
        "quota": quota_to_dict(plan, provider_id, daily),
        "quotas": {pid: quota_to_dict(plan, pid, None) for pid in PROVIDERS},
    }


def subtitles_payload(payload: Any) -> dict[str, Any]:
    project, _ = parse_payload(payload)
    plan = plan_project(project)
    cues = build_cues(plan)
    return {
        "summary": summary_dict(plan),
        "issues": issues_to_list(plan),
        "cues": [
            {
                "index": c.index,
                "start": c.start,
                "end": c.end,
                "text": c.text,
                "words": [asdict(w) for w in c.words],
            }
            for c in cues
        ],
        "srt": to_srt(cues),
        "vtt": to_vtt(cues),
    }


def plan_payload(payload: Any) -> dict[str, Any]:
    """Full production plan: scenes, prompts, subtitles, quota, upload pack,
    report and ffmpeg plan. Validation errors are reported in-band
    (``summary.ok == False``) instead of failing the request, so the
    dashboard can show exactly what to fix."""
    project, options = parse_payload(payload)
    provider_id, daily = _provider_options(options)
    plan = plan_project(project)
    prompts = build_all_prompts(plan)
    quota = quota_plan(plan, provider_id, daily)
    subs = subtitles_payload({"project": project_to_dict(project)})
    return {
        "summary": summary_dict(plan),
        "issues": issues_to_list(plan),
        "project": project_to_dict(project),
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
                "camera": s.scene.camera,
                "generation_prompt": prompts[s.index],
            }
            for s in plan.scenes
        ],
        "quota": quota_to_dict(plan, provider_id, daily),
        "quotas": {pid: quota_to_dict(plan, pid, None) for pid in PROVIDERS},
        "subtitles": {"cues": subs["cues"], "srt": subs["srt"], "vtt": subs["vtt"]},
        "upload_pack": upload_pack(plan),
        "report_md": report_markdown(plan, quota),
        "ffmpeg_plan": ffmpeg_plan(plan),
        "voice": {
            "adapter": "mock",
            "note": (
                "Mock TTS only: timing manifest + silent WAV placeholders. "
                "No real voice is generated; plug in a real TTS adapter for audio."
            ),
            "segments": [
                {
                    "scene_index": s.index,
                    "speaker": s.scene.speaker,
                    "estimated_seconds": s.estimated_seconds,
                    "file": f"voice/scene-{s.index + 1:02d}-{s.scene.speaker}.wav",
                }
                for s in plan.scenes
            ],
        },
    }
