import json
import tempfile
import unittest
import wave
from pathlib import Path

from shortsforge.cli import main
from shortsforge.loader import load_project, project_from_markdown
from shortsforge.planner import plan_project
from shortsforge.voice import CommandTTSAdapter, MockTTSAdapter

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class LoaderTests(unittest.TestCase):
    def test_load_json_sample(self):
        project = load_project(EXAMPLES / "sample-story.json")
        self.assertEqual(project.language, "hi")
        self.assertEqual(len(project.scenes), 5)
        self.assertEqual(len(project.characters), 2)
        self.assertIn("bolt", project.speakers)
        plan = plan_project(project)
        self.assertTrue(plan.ok, [str(i) for i in plan.issues])
        self.assertEqual(plan.total_seconds, 40.0)

    def test_load_markdown_sample(self):
        project = load_project(EXAMPLES / "sample-story.md")
        self.assertEqual(len(project.scenes), 2)
        self.assertEqual(project.characters[0].name, "Bolt")
        self.assertTrue(plan_project(project).ok)

    def test_markdown_defaults(self):
        project = project_from_markdown("# T\n\n## Scene 1\nnarration: hello dost\nvisual: robot\n")
        self.assertEqual(project.scenes[0].duration, 8.0)
        self.assertEqual(project.scenes[0].motion, "true-motion")


class VoiceTests(unittest.TestCase):
    def test_mock_adapter_writes_manifest_and_wav(self):
        plan = plan_project(load_project(EXAMPLES / "sample-story.json"))
        with tempfile.TemporaryDirectory() as tmp:
            segments = MockTTSAdapter().synthesize(plan, Path(tmp))
            self.assertEqual(len(segments), 5)
            manifest = json.loads((Path(tmp) / "voice-manifest.json").read_text())
            self.assertEqual(manifest["adapter"], "mock")
            wav_path = Path(tmp) / segments[0].audio_file
            with wave.open(str(wav_path)) as wav:
                self.assertGreater(wav.getnframes(), 0)
                self.assertEqual(wav.getframerate(), 16000)

    def test_command_adapter_is_honest_stub(self):
        plan = plan_project(load_project(EXAMPLES / "sample-story.json"))
        adapter = CommandTTSAdapter("tts --voice {voice} --out {out} --text {text}")
        with self.assertRaises(NotImplementedError):
            adapter.synthesize(plan, Path("/tmp"))


class CliTests(unittest.TestCase):
    def test_validate_sample_ok(self):
        self.assertEqual(main(["validate", str(EXAMPLES / "sample-story.json")]), 0)

    def test_quota_command(self):
        self.assertEqual(main(["quota", str(EXAMPLES / "sample-story.json")]), 0)

    def test_plan_writes_all_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc = main(["plan", str(EXAMPLES / "sample-story.json"), "--out", tmp])
            self.assertEqual(rc, 0)
            for name in [
                "plan.json",
                "subtitles.srt",
                "subtitles.vtt",
                "report.md",
                "report.html",
                "upload-pack.md",
                "ffmpeg-plan.txt",
                "prompts.json",
                "voice/voice-manifest.json",
            ]:
                self.assertTrue((Path(tmp) / name).exists(), name)
            data = json.loads((Path(tmp) / "plan.json").read_text())
            self.assertEqual(data["quota"]["clips_total"], 5)
            self.assertEqual(data["quota"]["clips_today"], 5)
            upload = (Path(tmp) / "upload-pack.md").read_text()
            self.assertIn("AI", upload)  # disclosure present

    def test_validate_rejects_poster_project(self):
        bad = {
            "title": "Bad",
            "language": "hi",
            "scenes": [
                {"narration": "line hai", "visual": "poster", "motion": "poster-zoom"}
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(bad))
            self.assertEqual(main(["validate", str(path)]), 1)


if __name__ == "__main__":
    unittest.main()
