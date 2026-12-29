import unittest

from shortsforge.models import Character, Project, Scene
from shortsforge.planner import (
    estimate_narration_seconds,
    plan_project,
    split_narration,
    validate_project,
)


def make_project(**kwargs) -> Project:
    base = dict(
        title="Test",
        language="hi",
        hook="Hook line",
        characters=[Character(name="Bolt", description="small robot")],
        scenes=[
            Scene(
                narration="Ek chhota robot aasmaan ki taraf dekh raha tha aur muskura raha tha",
                visual="robot looking at the sky",
                duration=8,
            )
        ],
    )
    base.update(kwargs)
    return Project(**base)


class TimingTests(unittest.TestCase):
    def test_estimate_scales_with_words(self):
        short = estimate_narration_seconds("Ek do teen chaar paanch", "hi")
        long = estimate_narration_seconds(" ".join(["shabd"] * 26), "hi")
        self.assertGreater(long, short)
        self.assertAlmostEqual(long, 12.0, delta=1.5)  # 26 words @130wpm = 12s

    def test_english_faster_than_hindi(self):
        text = " ".join(["word"] * 30)
        self.assertLess(
            estimate_narration_seconds(text, "en"),
            estimate_narration_seconds(text, "hi"),
        )

    def test_empty_narration_is_zero(self):
        self.assertEqual(estimate_narration_seconds("", "hi"), 0.0)

    def test_split_long_narration(self):
        text = " ".join(["yeh ek lambi kahani hai doston"] * 10) + "."
        chunks = split_narration(text, "hi", max_seconds=8)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(estimate_narration_seconds(chunk, "hi"), 9.5)

    def test_split_short_narration_unchanged(self):
        self.assertEqual(split_narration("Chhoti si line hai", "hi", 8), ["Chhoti si line hai"])


class ValidationTests(unittest.TestCase):
    def test_clean_project_has_no_errors(self):
        plan = plan_project(make_project())
        self.assertTrue(plan.ok)
        self.assertEqual(plan.total_seconds, 8.0)
        self.assertEqual(plan.scenes[0].start, 0.0)
        self.assertEqual(plan.scenes[0].end, 8.0)

    def test_poster_motion_rejected(self):
        project = make_project(
            scenes=[Scene(narration="line hai yahan par", visual="poster", motion="poster-zoom")]
        )
        errors = [i for i in validate_project(project) if i.level == "error"]
        self.assertTrue(any("true motion" in i.message for i in errors))

    def test_slideshow_rejected(self):
        project = make_project(
            scenes=[Scene(narration="line hai yahan par", visual="slides", motion="slideshow")]
        )
        self.assertTrue(any(i.level == "error" for i in validate_project(project)))

    def test_missing_visual_and_narration(self):
        project = make_project(scenes=[Scene(narration="", visual="")])
        errors = [i.message for i in validate_project(project) if i.level == "error"]
        self.assertTrue(any("narration" in m for m in errors))
        self.assertTrue(any("visual" in m for m in errors))

    def test_long_narration_warns(self):
        project = make_project(
            scenes=[
                Scene(
                    narration=" ".join(["shabd"] * 40),
                    visual="robot running",
                    duration=8,
                )
            ]
        )
        warnings = [i.message for i in validate_project(project) if i.level == "warning"]
        self.assertTrue(any("shorten" in m or "split" in m for m in warnings))

    def test_bad_language_errors(self):
        project = make_project(language="xx")
        self.assertTrue(any(i.level == "error" for i in validate_project(project)))

    def test_timeline_accumulates(self):
        project = make_project(
            scenes=[
                Scene(narration="pehli line yahan hai dost", visual="a", duration=8),
                Scene(narration="dusri line yahan hai dost", visual="b", duration=6),
            ]
        )
        plan = plan_project(project)
        self.assertEqual(plan.scenes[1].start, 8.0)
        self.assertEqual(plan.total_seconds, 14.0)


if __name__ == "__main__":
    unittest.main()
