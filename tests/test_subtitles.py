import unittest

from shortsforge.models import Character, Project, Scene
from shortsforge.planner import plan_project
from shortsforge.subtitles import build_cues, to_srt, to_vtt, word_timings


def sample_plan():
    project = Project(
        title="Test",
        language="hi",
        hook="hook",
        characters=[Character(name="Bolt", description="robot")],
        scenes=[
            Scene(
                narration="Ek chhota robot aasmaan se gira tara dhoondhne nikla tha",
                visual="robot",
                duration=8,
            ),
            Scene(narration="Subah hote hi tara chamak utha", visual="sunrise", duration=8),
        ],
    )
    return plan_project(project)


class SubtitleTests(unittest.TestCase):
    def test_word_timings_cover_duration(self):
        timings = word_timings("ek do teen chaar", start=2.0, duration=4.0)
        self.assertEqual(len(timings), 4)
        self.assertAlmostEqual(timings[0].start, 2.0)
        self.assertAlmostEqual(timings[-1].end, 6.0, delta=0.01)
        for a, b in zip(timings, timings[1:]):
            self.assertLessEqual(a.end, b.start + 0.001)

    def test_cues_respect_word_limit(self):
        cues = build_cues(sample_plan(), max_words_per_cue=4)
        self.assertGreater(len(cues), 2)
        for cue in cues:
            self.assertLessEqual(len(cue.text.split()), 4)
            self.assertLess(cue.start, cue.end)

    def test_srt_format(self):
        srt = to_srt(build_cues(sample_plan()))
        self.assertIn("-->", srt)
        self.assertIn(",", srt.splitlines()[1])  # SRT uses comma decimals
        self.assertTrue(srt.startswith("1\n00:00:00,000"))

    def test_vtt_format(self):
        vtt = to_vtt(build_cues(sample_plan()))
        self.assertTrue(vtt.startswith("WEBVTT"))
        self.assertIn(".", vtt.splitlines()[2])  # VTT uses dot decimals

    def test_second_scene_starts_after_first(self):
        cues = build_cues(sample_plan())
        starts = [c.start for c in cues]
        self.assertEqual(starts, sorted(starts))
        self.assertTrue(any(c.start >= 8.0 for c in cues))


if __name__ == "__main__":
    unittest.main()
