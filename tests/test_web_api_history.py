"""Tests for the service layer, SQLite history, JSON API and dashboard."""

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shortsforge.service import ApiError, plan_payload, validate_payload
from shortsforge.storage import HistoryStore
from shortsforge.web import SAMPLE_PROJECT, make_server


def request(base, method, path, payload=None, raw=None):
    data = raw
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.headers, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read().decode("utf-8")


class ServiceLayerTests(unittest.TestCase):
    def test_plan_payload_full_shape(self):
        result = plan_payload({"project": SAMPLE_PROJECT})
        self.assertTrue(result["summary"]["ok"])
        self.assertEqual(result["summary"]["scene_count"], 5)
        self.assertEqual(result["summary"]["total_seconds"], 40.0)
        self.assertEqual(result["quota"]["provider"], "flow-veo")
        self.assertEqual(result["quota"]["clips_total"], 5)
        self.assertEqual(set(result["quotas"]), {"flow-veo", "kling", "comfyui"})
        self.assertIn("Bolt", result["scenes"][0]["generation_prompt"])
        self.assertIn("-->", result["subtitles"]["srt"])
        self.assertTrue(result["subtitles"]["vtt"].startswith("WEBVTT"))
        self.assertIn("#shorts", result["upload_pack"]["hashtags"])
        self.assertIn("Production report", result["report_md"])
        self.assertEqual(result["voice"]["adapter"], "mock")

    def test_bare_project_and_markdown_payloads(self):
        self.assertTrue(validate_payload(SAMPLE_PROJECT)["summary"]["ok"])
        md = (
            "# Test Kahani\nlanguage: hi\nhook: Hook line\n"
            "character: Golu | chhota ladka | laal hoodie\n\n"
            "## Scene 1\nnarration: Golu subah utha aur park gaya.\n"
            "visual: Golu runs to the park, true motion\n"
            "duration: 8\nmotion: true-motion\n"
        )
        result = validate_payload({"markdown": md})
        self.assertEqual(result["summary"]["scene_count"], 1)

    def test_poster_motion_reported_not_raised(self):
        bad = json.loads(json.dumps(SAMPLE_PROJECT))
        bad["scenes"][0]["motion"] = "poster-zoom"
        result = plan_payload({"project": bad})
        self.assertFalse(result["summary"]["ok"])
        self.assertTrue(any(i["level"] == "error" for i in result["issues"]))

    def test_bad_payloads_raise_api_error(self):
        with self.assertRaises(ApiError) as ctx:
            validate_payload({"project": {"scenes": "not-a-list"}})
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(ApiError):
            plan_payload({"project": SAMPLE_PROJECT, "provider": "nope"})
        with self.assertRaises(ApiError):
            plan_payload({"project": SAMPLE_PROJECT, "daily_credits": -5})
        with self.assertRaises(ApiError):
            validate_payload(["not", "a", "dict"])


class HistoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = HistoryStore(Path(self.tmp.name) / "history.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_list_get_delete_roundtrip(self):
        plan = plan_payload({"project": SAMPLE_PROJECT})
        pid = self.store.save(plan)
        self.assertEqual(self.store.count(), 1)
        listing = self.store.list()
        self.assertEqual(listing[0]["id"], pid)
        self.assertEqual(listing[0]["title"], SAMPLE_PROJECT["title"])
        record = self.store.get(pid)
        self.assertEqual(record["project"]["title"], SAMPLE_PROJECT["title"])
        self.assertEqual(record["plan"]["summary"]["scene_count"], 5)
        self.assertTrue(self.store.delete(pid))
        self.assertFalse(self.store.delete(pid))
        self.assertIsNone(self.store.get(pid))
        self.assertEqual(self.store.count(), 0)


class WebApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = make_server("127.0.0.1", 0, Path(cls.tmp.name) / "web.db")
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def test_dashboard_is_self_contained_bilingual(self):
        status, headers, body = request(self.base, "GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("कहानी", body)
        self.assertIn("Build plan", body)
        self.assertNotIn('src="http', body)  # no external CDN scripts
        self.assertNotIn('href="http', body)  # no external stylesheets/fonts

    def test_health_providers_sample(self):
        status, _, body = request(self.base, "GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")
        status, _, body = request(self.base, "GET", "/api/providers")
        ids = [p["id"] for p in json.loads(body)["providers"]]
        self.assertEqual(ids, ["flow-veo", "kling", "comfyui"])
        status, _, body = request(self.base, "GET", "/api/sample")
        self.assertEqual(json.loads(body)["project"]["title"], SAMPLE_PROJECT["title"])

    def test_validate_quota_subtitles_endpoints(self):
        status, _, body = request(self.base, "POST", "/api/validate",
                                  {"project": SAMPLE_PROJECT})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["summary"]["ok"])

        status, _, body = request(self.base, "POST", "/api/quota",
                                  {"project": SAMPLE_PROJECT, "provider": "kling",
                                   "daily_credits": 30})
        quota = json.loads(body)["quota"]
        self.assertEqual(status, 200)
        self.assertEqual(quota["provider"], "kling")
        self.assertGreaterEqual(quota["clips_total"], 5)

        status, _, body = request(self.base, "POST", "/api/subtitles",
                                  {"project": SAMPLE_PROJECT})
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertGreater(len(data["cues"]), 5)
        self.assertIn("-->", data["srt"])

    def test_plan_saves_history_and_downloads(self):
        status, _, body = request(self.base, "POST", "/api/plan",
                                  {"project": SAMPLE_PROJECT})
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIsNotNone(data["history_id"])
        pid = data["history_id"]

        status, _, body = request(self.base, "GET", "/api/history")
        self.assertTrue(any(p["id"] == pid for p in json.loads(body)["projects"]))

        status, _, body = request(self.base, "GET", f"/api/history/{pid}")
        self.assertEqual(json.loads(body)["project"]["title"], SAMPLE_PROJECT["title"])

        status, headers, body = request(
            self.base, "GET", f"/api/history/{pid}/download?format=srt")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn("-->", body)

        status, _, _ = request(self.base, "DELETE", f"/api/history/{pid}")
        self.assertEqual(status, 200)
        status, _, body = request(self.base, "GET", f"/api/history/{pid}")
        self.assertEqual(status, 404)
        self.assertIn("error", json.loads(body))

    def test_plan_save_false_and_invalid_not_saved(self):
        _, _, body = request(self.base, "GET", "/api/history")
        before = len(json.loads(body)["projects"])
        status, _, body = request(self.base, "POST", "/api/plan",
                                  {"project": SAMPLE_PROJECT, "save": False})
        self.assertIsNone(json.loads(body)["history_id"])
        bad = json.loads(json.dumps(SAMPLE_PROJECT))
        bad["scenes"] = []
        status, _, body = request(self.base, "POST", "/api/plan", {"project": bad})
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["summary"]["ok"])
        self.assertIsNone(json.loads(body)["history_id"])
        _, _, body = request(self.base, "GET", "/api/history")
        self.assertEqual(len(json.loads(body)["projects"]), before)

    def test_error_responses(self):
        status, _, body = request(self.base, "POST", "/api/plan", raw=b"{not json")
        self.assertEqual(status, 400)
        self.assertIn("not valid JSON", json.loads(body)["error"]["message"])

        status, _, body = request(self.base, "POST", "/api/plan",
                                  {"project": SAMPLE_PROJECT, "provider": "nope"})
        self.assertEqual(status, 400)
        self.assertIn("known_providers", json.loads(body)["error"]["details"])

        status, _, _ = request(self.base, "GET", "/api/plan")
        self.assertEqual(status, 405)
        status, _, _ = request(self.base, "GET", "/api/unknown")
        self.assertEqual(status, 404)
        status, _, _ = request(self.base, "DELETE", "/api/history/999999")
        self.assertEqual(status, 404)
        status, _, _ = request(self.base, "GET", "/api/history/1/download?format=pdf")
        self.assertIn(status, (400, 404))  # 404 if id 1 was already deleted


if __name__ == "__main__":
    unittest.main()
