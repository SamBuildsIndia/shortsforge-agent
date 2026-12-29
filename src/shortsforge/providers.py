"""Video provider planning: clip lengths, credit quota, prompt building.

Providers are modelled as data, not live integrations. Numbers are planning
estimates — always confirm current pricing/credits on the provider's site
before spending anything.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import Project, Scene
from .planner import ProductionPlan, clips_needed


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    clip_seconds: float
    credits_per_clip: float  # 0 = local/free compute
    default_daily_credits: float
    watermark: str
    notes: str


PROVIDERS: dict[str, Provider] = {
    "flow-veo": Provider(
        id="flow-veo",
        name="Google Flow / Veo",
        clip_seconds=8.0,
        credits_per_clip=10,
        default_daily_credits=50,
        watermark="small Veo watermark on free tier (region dependent)",
        notes="Strong glossy 3D toon motion; plan around the daily free-credit refresh.",
    ),
    "kling": Provider(
        id="kling",
        name="Kling AI",
        clip_seconds=5.0,
        credits_per_clip=10,
        default_daily_credits=0,
        watermark="AI/Kling marks on free tier",
        notes="Good image-to-video; free queue can be slow. Credit cost varies by model/mode.",
    ),
    "comfyui": Provider(
        id="comfyui",
        name="ComfyUI (local)",
        clip_seconds=5.0,
        credits_per_clip=0,
        default_daily_credits=0,
        watermark="none",
        notes="Runs on your own GPU; no credits, but needs strong hardware and setup.",
    ),
}


@dataclass
class QuotaPlan:
    provider: Provider
    clips_total: int
    credits_total: float
    daily_credits: float
    clips_today: int
    clips_later: int
    days_needed: int
    per_scene_clips: list[int]


def quota_plan(plan: ProductionPlan, provider_id: str, daily_credits: float | None = None) -> QuotaPlan:
    if provider_id not in PROVIDERS:
        raise ValueError(f"Unknown provider '{provider_id}'. Known: {sorted(PROVIDERS)}")
    provider = PROVIDERS[provider_id]
    per_scene = [clips_needed(s.scene.duration, provider.clip_seconds) for s in plan.scenes]
    clips_total = sum(per_scene)
    credits_total = clips_total * provider.credits_per_clip
    daily = provider.default_daily_credits if daily_credits is None else daily_credits

    if provider.credits_per_clip == 0:
        # Local compute: everything can be rendered today, hardware permitting.
        return QuotaPlan(provider, clips_total, 0, daily, clips_total, 0, 1, per_scene)
    if daily <= 0:
        return QuotaPlan(provider, clips_total, credits_total, daily, 0, clips_total, 0, per_scene)

    clips_today = min(clips_total, int(daily // provider.credits_per_clip))
    days = -(-credits_total // daily) if credits_total else 0  # ceil
    return QuotaPlan(
        provider=provider,
        clips_total=clips_total,
        credits_total=credits_total,
        daily_credits=daily,
        clips_today=clips_today,
        clips_later=clips_total - clips_today,
        days_needed=int(days),
        per_scene_clips=per_scene,
    )


TRUE_MOTION_REQUIREMENTS = (
    "true motion in every frame, characters actually move and act, "
    "camera moves with intent, no poster zoom, no slideshow, no static image, "
    "no Ken Burns effect, no morphing faces, no extra fingers"
)


def build_scene_prompt(project: Project, scene: Scene) -> str:
    """Character-consistent generation prompt for one scene."""
    parts = [f"Style: {project.style}, vertical {project.aspect_ratio}."]
    for character in project.characters:
        parts.append(character.prompt_block() + ".")
    parts.append(f"Scene: {scene.visual}")
    if scene.camera:
        parts.append(f"Camera: {scene.camera}.")
    parts.append(f"Motion rules: {TRUE_MOTION_REQUIREMENTS}.")
    return " ".join(parts)


def build_all_prompts(plan: ProductionPlan) -> list[str]:
    return [build_scene_prompt(plan.project, s.scene) for s in plan.scenes]
