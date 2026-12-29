"""Production report (Markdown + HTML) for a planned project."""

from __future__ import annotations

import html

from .planner import ProductionPlan
from .providers import QuotaPlan, build_all_prompts


def report_markdown(plan: ProductionPlan, quota: QuotaPlan | None = None) -> str:
    project = plan.project
    prompts = build_all_prompts(plan)
    lines = [
        f"# Production report: {project.title}",
        "",
        f"- Language: {project.language}",
        f"- Style: {project.style}",
        f"- Aspect ratio: {project.aspect_ratio}",
        f"- Scenes: {len(plan.scenes)}",
        f"- Planned runtime: {plan.total_seconds:.1f}s",
        f"- Hook: {project.hook or '(not set)'}",
        "",
        "## Issues",
    ]
    lines += [f"- {issue}" for issue in plan.issues] or ["- None. Plan is clean."]
    if quota is not None:
        lines += [
            "",
            "## Provider quota",
            f"- Provider: {quota.provider.name} ({quota.provider.clip_seconds:.0f}s clips)",
            f"- Clips needed: {quota.clips_total} ({quota.credits_total:.0f} credits)",
            f"- Daily credits: {quota.daily_credits:.0f}",
            f"- Clips possible today: {quota.clips_today}; later: {quota.clips_later}",
            f"- Days needed: {quota.days_needed if quota.days_needed else 'unknown (no daily credits set)'}",
            f"- Watermark: {quota.provider.watermark}",
        ]
    lines += ["", "## Scenes"]
    for planned, prompt in zip(plan.scenes, prompts):
        scene = planned.scene
        lines += [
            "",
            f"### Scene {planned.index + 1} ({planned.start:.1f}s–{planned.end:.1f}s)",
            f"- Speaker: {scene.speaker}",
            f"- Narration ({planned.estimated_seconds:.1f}s estimated): {scene.narration}",
            f"- Visual: {scene.visual}",
            f"- Motion: {scene.motion}",
            f"- Generation prompt: {prompt}",
        ]
        if len(planned.narration_chunks) > 1:
            lines.append(f"- Narration split into {len(planned.narration_chunks)} chunks:")
            lines += [f"  - {chunk}" for chunk in planned.narration_chunks]
    lines.append("")
    return "\n".join(lines)


def report_html(plan: ProductionPlan, quota: QuotaPlan | None = None) -> str:
    md = report_markdown(plan, quota)
    # Deliberately tiny renderer: headings + preformatted body, fully escaped.
    body_lines: list[str] = []
    for line in md.splitlines():
        esc = html.escape(line)
        if line.startswith("# "):
            body_lines.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("## "):
            body_lines.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("### "):
            body_lines.append(f"<h3>{html.escape(line[4:])}</h3>")
        elif line.startswith("- "):
            body_lines.append(f"<p class='item'>{esc}</p>")
        elif line.strip():
            body_lines.append(f"<p>{esc}</p>")
    return (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(plan.project.title)} — production report</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;"
        "padding:0 1rem;line-height:1.55}.item{margin:.25rem 0 .25rem 1rem}</style>"
        "</head><body>\n" + "\n".join(body_lines) + "\n</body></html>\n"
    )
