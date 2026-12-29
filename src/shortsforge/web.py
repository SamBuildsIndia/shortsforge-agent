"""Web dashboard + JSON API server (Python stdlib only, no CDN).

Run it with::

    PYTHONPATH=src python3 -m shortsforge web --port 8765
    # or: shortsforge web

Then open http://127.0.0.1:8765/ in a browser.

Endpoints
---------
GET    /                              dashboard (Hindi + English UI)
GET    /api/health                    {"status": "ok", "version": ...}
GET    /api/providers                 provider planning catalog
GET    /api/sample                    sample story project JSON
POST   /api/validate                  {"project": {...}} -> summary + issues
POST   /api/plan                      full plan; saved to history when valid
                                      (pass {"save": false} to skip saving)
POST   /api/quota                     provider clip/credit planning
POST   /api/subtitles                 cues + SRT + WebVTT
GET    /api/history                   saved projects (newest first)
GET    /api/history/<id>              one saved project + its plan
DELETE /api/history/<id>              delete a saved project
GET    /api/history/<id>/download?format=srt|vtt|report|json

Security note: local, single-user tool. There is no authentication; bind to
127.0.0.1 (the default) and do not expose it publicly without adding auth.
"""

from __future__ import annotations

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import __version__
from .dashboard import DASHBOARD_HTML
from .service import (
    ApiError,
    plan_payload,
    providers_catalog,
    quota_payload,
    subtitles_payload,
    validate_payload,
)
from .storage import DEFAULT_DB_PATH, HistoryStore

MAX_BODY_BYTES = 1_000_000  # 1 MB of story JSON is plenty

SAMPLE_PROJECT: dict[str, Any] = {
    "title": "Chhota Robot Aur Khoya Hua Tara",
    "language": "hi",
    "style": "glossy 3d toon, cinematic lighting, vibrant colours",
    "aspect_ratio": "9:16",
    "hook": "Ek chhota robot aasmaan se gira tara dhoondhne nikla!",
    "characters": [
        {
            "name": "Bolt",
            "description": "small round glossy white-and-orange robot with big glowing blue eyes and tiny wheels",
            "wardrobe": "orange scarf, never changes",
        },
        {
            "name": "Tara",
            "description": "tiny glowing golden star with a sleepy smiling face",
            "wardrobe": "soft golden glow",
        },
    ],
    "speakers": {
        "narrator": {"voice": "mock-hindi-narrator", "language": "hi", "rate": 1.0},
        "bolt": {"voice": "mock-hindi-kid", "language": "hi", "rate": 1.05},
    },
    "scenes": [
        {
            "narration": "Ek raat aasmaan se ek chhota sa tara seedha Bolt ke aangan mein aa gira!",
            "visual": "Bolt the little robot looks up in surprise as a glowing golden star falls into his garden, sparkles everywhere",
            "duration": 8,
            "speaker": "narrator",
            "motion": "true-motion",
            "camera": "fast push-in on Bolt's surprised face",
        },
        {
            "narration": "Tara bola, mujhe subah hone se pehle aasmaan wapas jaana hai, warna meri roshni bujh jayegi!",
            "visual": "Tara the tiny star speaks sadly while Bolt listens, holding Tara gently in both hands",
            "duration": 8,
            "speaker": "bolt",
            "motion": "true-motion",
            "camera": "slow orbit around Bolt and Tara",
        },
        {
            "narration": "Bolt ne apni chhoti si rocket cycle nikali aur Tara ko lekar pahadi ki taraf daud pada!",
            "visual": "Bolt rides a tiny rocket cycle up a winding hill road at night, Tara glowing in the front basket",
            "duration": 8,
            "speaker": "narrator",
            "motion": "true-motion",
            "camera": "tracking shot beside the rocket cycle",
        },
        {
            "narration": "Pahadi ke upar tez hawa chali, lekin Bolt ne Tara ko zor se pakda aur haar nahi maani!",
            "visual": "Strong wind bends the trees on the hilltop, Bolt holds Tara tightly, scarf flying in the wind",
            "duration": 8,
            "speaker": "narrator",
            "motion": "true-motion",
            "camera": "dramatic low angle, clouds racing past",
        },
        {
            "narration": "Subah ki pehli kiran ke saath Tara aasmaan mein chamka, aur Bolt muskurakar bola, dost kabhi akela nahi hota!",
            "visual": "Sunrise over the hill, Tara rises glowing into the sky, Bolt waves happily from the hilltop",
            "duration": 8,
            "speaker": "bolt",
            "motion": "true-motion",
            "camera": "slow pull-back to a wide sunrise shot",
        },
    ],
}

_HISTORY_RE = re.compile(r"^/api/history/(\d+)$")
_DOWNLOAD_RE = re.compile(r"^/api/history/(\d+)/download$")
_POST_ROUTES = {"/api/validate", "/api/plan", "/api/quota", "/api/subtitles"}


def make_handler(store: HistoryStore) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = f"ShortsForge/{__version__}"

        # -- helpers -----------------------------------------------------
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass  # keep the terminal clean; errors still return JSON

        def _send_json(self, status: int, data: Any) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, status: int, text: str, content_type: str,
                       filename: str | None = None) -> None:
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Any:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                raise ApiError(400, "Request body is empty; send a JSON object.")
            if length > MAX_BODY_BYTES:
                raise ApiError(413, f"Request body too large (max {MAX_BODY_BYTES} bytes).")
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ApiError(400, f"Body is not valid JSON: {exc}") from exc

        def _dispatch(self, fn: Any) -> None:
            try:
                fn()
            except ApiError as exc:
                self._send_json(exc.status, exc.to_dict())
            except BrokenPipeError:
                pass
            except Exception as exc:  # pragma: no cover - defensive
                self._send_json(500, ApiError(500, f"Internal error: {exc}").to_dict())

        # -- routes ------------------------------------------------------
        def do_GET(self) -> None:
            self._dispatch(self._get)

        def do_POST(self) -> None:
            self._dispatch(self._post)

        def do_DELETE(self) -> None:
            self._dispatch(self._delete)

        def _get(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if path == "/":
                self._send_text(200, DASHBOARD_HTML, "text/html; charset=utf-8")
            elif path == "/api/health":
                self._send_json(200, {"status": "ok", "version": __version__,
                                      "history_count": store.count()})
            elif path == "/api/providers":
                self._send_json(200, {"providers": providers_catalog()})
            elif path == "/api/sample":
                self._send_json(200, {"project": SAMPLE_PROJECT})
            elif path == "/api/history":
                limit = parse_qs(parsed.query).get("limit", ["50"])[0]
                try:
                    limit_int = int(limit)
                except ValueError as exc:
                    raise ApiError(400, "'limit' must be an integer.") from exc
                self._send_json(200, {"projects": store.list(limit_int)})
            elif match := _HISTORY_RE.match(path):
                record = store.get(int(match.group(1)))
                if record is None:
                    raise ApiError(404, f"No saved project with id {match.group(1)}.")
                self._send_json(200, record)
            elif match := _DOWNLOAD_RE.match(path):
                self._download(int(match.group(1)), parse_qs(parsed.query))
            elif path in _POST_ROUTES:
                raise ApiError(405, f"{path} needs POST with a JSON body.")
            else:
                raise ApiError(404, f"Unknown route: {path}")

        def _download(self, project_id: int, query: dict[str, list[str]]) -> None:
            record = store.get(project_id)
            if record is None:
                raise ApiError(404, f"No saved project with id {project_id}.")
            fmt = query.get("format", ["json"])[0].lower()
            plan = record["plan"]
            if fmt == "srt":
                self._send_text(200, plan["subtitles"]["srt"],
                                "text/plain; charset=utf-8", "subtitles.srt")
            elif fmt == "vtt":
                self._send_text(200, plan["subtitles"]["vtt"],
                                "text/vtt; charset=utf-8", "subtitles.vtt")
            elif fmt == "report":
                self._send_text(200, plan["report_md"],
                                "text/markdown; charset=utf-8", "report.md")
            elif fmt == "json":
                self._send_text(200, json.dumps(plan, ensure_ascii=False, indent=2),
                                "application/json; charset=utf-8", "plan.json")
            else:
                raise ApiError(400, "format must be one of: srt, vtt, report, json.")

        def _post(self) -> None:
            path = urlparse(self.path).path.rstrip("/") or "/"
            if path not in _POST_ROUTES:
                raise ApiError(404, f"Unknown route: {path}")
            payload = self._read_json_body()
            if path == "/api/validate":
                self._send_json(200, validate_payload(payload))
            elif path == "/api/quota":
                self._send_json(200, quota_payload(payload))
            elif path == "/api/subtitles":
                self._send_json(200, subtitles_payload(payload))
            elif path == "/api/plan":
                result = plan_payload(payload)
                save = not (isinstance(payload, dict) and payload.get("save") is False)
                result["history_id"] = (
                    store.save(result) if save and result["summary"]["ok"] else None
                )
                self._send_json(200, result)

        def _delete(self) -> None:
            path = urlparse(self.path).path.rstrip("/") or "/"
            match = _HISTORY_RE.match(path)
            if not match:
                raise ApiError(404, f"Unknown route: {path}")
            if not store.delete(int(match.group(1))):
                raise ApiError(404, f"No saved project with id {match.group(1)}.")
            self._send_json(200, {"deleted": True, "id": int(match.group(1))})

    return Handler


def make_server(host: str = "127.0.0.1", port: int = 8765,
                db_path: str | Path = DEFAULT_DB_PATH) -> ThreadingHTTPServer:
    store = HistoryStore(db_path)
    return ThreadingHTTPServer((host, port), make_handler(store))


def run(host: str = "127.0.0.1", port: int = 8765,
        db_path: str | Path = DEFAULT_DB_PATH) -> None:
    server = make_server(host, port, db_path)
    print(f"ShortsForge dashboard: http://{host}:{server.server_address[1]}/")
    print(f"History database: {db_path}  (local only, no login — do not expose publicly)")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shortsforge-web",
                                     description="ShortsForge web dashboard + JSON API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH),
                        help="SQLite history database path")
    args = parser.parse_args(argv)
    run(args.host, args.port, args.db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
