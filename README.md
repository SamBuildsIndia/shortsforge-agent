# ShortsForge Agent

**AI video + voice production planner for Hindi / Odia / English Shorts creators.**
कहानी डालो, पूरा production plan पाओ — scene timeline, narration timing, subtitles,
provider credits का हिसाब, character-consistent generation prompts और upload pack,
एक ही जगह।

ShortsForge is a portfolio-grade IT software project built with **pure Python
standard library** (zero third-party dependencies): a CLI, a web dashboard, a
JSON API and a SQLite project history, all sharing one tested domain core.

> **Honest status:** v0.2.0, a new personal project. It has no users, stars or
> downloads yet, and this README claims none. Voice is a **mock TTS** (timing
> manifest + silent WAV placeholders — no real voice is generated), and video
> providers (Flow/Veo, Kling, ComfyUI) are **planning data**, not live
> integrations. See [Limitations](#limitations).

<!-- Screenshots: add dashboard screenshots here once captured, e.g.
     ![Dashboard](docs/screenshots/dashboard.png)
     Placeholder: docs/screenshots/ is reserved for them. -->

## Features

- **Story input** — paste or upload a story as JSON or Markdown (title,
  language `hi`/`od`/`en`, hook, locked characters, per-speaker voice config,
  scenes with narration + visual prompt + duration).
- **Scene planner** — per-language narration timing (Hindi 130 wpm, Odia
  125 wpm, English 150 wpm + pauses), overflow / dead-air warnings, long-line
  splitting, and a **true-motion guardrail**: `poster-zoom` / `slideshow` /
  `static` scenes are validation errors by design.
- **Subtitles** — SRT + WebVTT with length-weighted word-level timing.
- **Provider quota planning** — clips and credits for Google Flow/Veo, Kling
  and local ComfyUI; how many clips fit in today's free credits vs later days.
- **Character-consistent prompts** — locked character sheet and true-motion
  rules injected into every scene's generation prompt.
- **Upload pack** — title, description, hashtags, pinned comment and AI
  disclosure in Hindi, Odia or English.
- **Web dashboard** — Hindi + English UI, timeline view, quota table, prompt
  viewer, subtitle table, one-click downloads (SRT / VTT / report / plan
  JSON). Fully self-contained: no CDN, no external assets.
- **JSON API** — REST-style endpoints mirroring every CLI command, with
  structured error responses.
- **Project history** — every valid plan saved to SQLite; list, reopen and
  delete past projects from the dashboard.
- **CLI** — the same pipeline from the terminal: `plan.json`, subtitles,
  voice manifest, report, upload pack, ffmpeg render plan.

## Quick start

Requires Python ≥ 3.10. Nothing to install.

### Web dashboard (recommended)

```bash
cd shortsforge-agent
PYTHONPATH=src python3 -m shortsforge web --port 8765
```

Open <http://127.0.0.1:8765/> — the sample story loads automatically. Press
**Plan बनाओ · Build plan** to see the timeline, quota, prompts, subtitles and
upload pack. History is stored in `~/.shortsforge/history.db` (override with
`--db path/to/history.db`).

### CLI

```bash
PYTHONPATH=src python3 -m shortsforge validate examples/sample-story.json
PYTHONPATH=src python3 -m shortsforge plan examples/sample-story.json --out out
PYTHONPATH=src python3 -m shortsforge quota examples/sample-story.json --provider kling
PYTHONPATH=src python3 -m shortsforge subtitles examples/sample-story.json --out out
PYTHONPATH=src python3 -m shortsforge report examples/sample-story.json --out out
```

Or install it properly (`pip install .`) and use the `shortsforge` command.

### Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
# Ran 43 tests — OK
```

## JSON API

| Method | Route | What it does |
|---|---|---|
| GET | `/api/health` | status, version, history count |
| GET | `/api/providers` | provider planning catalog |
| GET | `/api/sample` | sample story project |
| POST | `/api/validate` | summary + issues for a project |
| POST | `/api/plan` | full production plan (saved to history if valid; `{"save": false}` skips) |
| POST | `/api/quota` | clip/credit planning per provider |
| POST | `/api/subtitles` | cues + SRT + WebVTT |
| GET | `/api/history` | saved projects, newest first |
| GET | `/api/history/<id>` | one saved project + its plan |
| DELETE | `/api/history/<id>` | delete a saved project |
| GET | `/api/history/<id>/download?format=srt\|vtt\|report\|json` | file download |

Request bodies accept `{"project": {...}, "provider": "flow-veo",
"daily_credits": 50}`, a bare project object, or `{"markdown": "..."}`.
Errors are JSON — `{"error": {"message": "...", "status": 400}}` — with proper
HTTP codes (400 invalid input, 404 unknown route/id, 405 wrong method, 413
body too large). Validation problems inside a project are reported in-band
(`summary.ok == false` plus an `issues` list) so a UI can show exactly what
to fix.

```bash
curl -X POST http://127.0.0.1:8765/api/plan \
  -H 'Content-Type: application/json' \
  -d @examples/sample-story.json
```

## Architecture

```
┌────────────────────────────┐   ┌────────────────────────────┐
│  Web dashboard (browser)   │   │  CLI (terminal)            │
│  Hindi + English UI        │   │  validate/plan/quota/...   │
└─────────────┬──────────────┘   └─────────────┬──────────────┘
              │ HTTP + JSON                    │ direct calls
┌─────────────▼──────────────┐                 │
│  web.py                    │                 │
│  ThreadingHTTPServer       │                 │
│  routing · errors · limits │                 │
└─────────────┬──────────────┘                 │
              │                                │
┌─────────────▼────────────────────────────────▼──────────────┐
│  service.py — payload parsing + JSON-ready operations        │
└─────────────┬───────────────────────────────────────────────┘
              │
┌─────────────▼───────────────────────────────────────────────┐
│  Domain core (pure, unit-tested)                            │
│  models · loader · planner · subtitles · providers ·        │
│  voice (mock TTS) · render (ffmpeg plan) · report           │
└─────────────┬───────────────────────────────────────────────┘
              │
┌─────────────▼──────────────┐
│  storage.py — SQLite       │
│  project history           │
└────────────────────────────┘
```

| Module | Responsibility |
|---|---|
| `models.py` | Project / Scene / Character / Speaker dataclasses, language + motion rules |
| `loader.py` | JSON and Markdown project parsing |
| `planner.py` | narration timing, validation, line splitting, timeline |
| `subtitles.py` | word timings, cue building, SRT/WebVTT writers |
| `providers.py` | provider catalog as data, quota math, prompt builder |
| `voice.py` | TTS adapter interface + mock adapter (silent WAV placeholders) |
| `render.py` | ffmpeg command plan (not executed), upload pack |
| `report.py` | Markdown/HTML production report |
| `service.py` | API-facing operations + serializers + `ApiError` |
| `storage.py` | thread-safe SQLite history store |
| `dashboard.py` | embedded single-page dashboard (HTML/CSS/JS, no CDN) |
| `web.py` | HTTP server, routing, downloads, error handling |
| `cli.py` | argparse CLI incl. the `web` command |

## Tech stack

- **Python 3.10+ standard library only** — `http.server`, `sqlite3`, `json`,
  `dataclasses`, `argparse`, `unittest`. Zero dependencies: runs anywhere
  Python runs, nothing to install or break.
- **Vanilla HTML/CSS/JavaScript** dashboard (fetch API, no framework, no
  build step, no CDN).
- **SQLite** for local project history.
- **ffmpeg** is planned for (command list generated), never executed on fake
  media.

## What I learned building this

This project is part of my Computer Science learning journey. Concepts it
exercises, in the order a learner meets them:

1. **Python fundamentals** — dataclasses, type hints, modules, argparse CLI.
2. **Data modelling** — turning a creative workflow (story → scenes → clips)
   into typed structures with validation rules.
3. **Algorithms** — words-per-minute duration estimation, greedy line
   splitting, length-weighted word timing, quota/ceiling math, timeline layout.
4. **APIs** — REST-style JSON endpoints, status codes, structured errors,
   request-size limits, a service layer between HTTP and domain logic.
5. **Databases** — SQLite schema design, CRUD, indexing, thread-safe access
   from a threaded HTTP server.
6. **Web UI** — responsive dashboard with fetch, DOM rendering, file upload
   and client-side downloads, in two languages (Hindi + English).
7. **Prompt engineering** — locked character sheets and motion rules injected
   into generation prompts for consistency across AI video clips.
8. **Media pipelines** — subtitle formats (SRT/WebVTT), voice-segment
   manifests, ffmpeg render planning.
9. **Testing** — 43 unit/integration tests, including live HTTP tests against
   an ephemeral server and a temporary database.

## Resume bullet points (truthful)

- Built **ShortsForge Agent**, a zero-dependency Python web app + CLI that
  turns Hindi/Odia/English story scripts into AI-video production plans
  (scene timeline, narration timing, SRT/WebVTT subtitles, provider credit
  quotas, generation prompts, upload pack).
- Designed a REST-style JSON API (11 endpoints) and a bilingual
  (Hindi/English) dashboard using only the Python standard library
  (`http.server`) and vanilla JavaScript — no frameworks, no CDN.
- Implemented SQLite-backed project history with list/view/delete/download,
  thread-safe for a threaded HTTP server.
- Wrote 43 automated tests (unit + live HTTP integration) covering the
  planner, subtitle timing, quota math, API error handling and storage.

## Limitations

- **Mock voice only.** The TTS adapter writes a timing manifest and silent
  WAV placeholders; no real speech is generated. Odia voice-over additionally
  needs a TTS provider that actually supports Odia.
- **Providers are planning data.** Flow/Veo, Kling and ComfyUI clip lengths
  and credit costs are estimates in a data table — no live integration, no
  API keys; confirm pricing on each provider's site before spending credits.
- **Timing is estimated** from a words-per-minute model and proportional word
  weighting — not forced alignment against real audio.
- **Local single-user tool.** No authentication; binds to `127.0.0.1` by
  default. Do not expose it publicly without adding auth, HTTPS, rate limits.
- **New project.** v0.2.0; no external users or adoption is claimed.

## Roadmap

- Real TTS adapters (Hindi first; Odia when a provider supports it) with
  forced-alignment subtitle timing.
- Provider job tracking: mark clips generated/approved, retry planning,
  thumbnail and title variants.
- MCP server wrapper so AI agents can call the planner as a tool.
- Optional accounts + hosted deployment (auth, per-user history).
- Shot-breakdown import: reference video → scene plan for an original remake.

## License

MIT — see [LICENSE](LICENSE).
