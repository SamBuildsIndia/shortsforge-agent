import unittest

from shortsforge.models import Character, Project, Scene
from shortsforge.planner import plan_project
from shortsforge.providers import build_scene_prompt, quota_plan


def plan_with_scenes(n: int, duration: float = 8.0):
    project = Project(
        title="Test",
        language="hi",
        hook="hook",
        characters=[
            Character(name="Bolt", description="small round robot", wardrobe="orange scarf")
        ],
        scenes=[
            Scene(narration="line number yahan par hai", visual=f"scene {i}", duration=duration)
            for i in range(n)
        ],
    )
    return plan_project(project)


class QuotaTests(unittest.TestCase):
    def test_flow_daily_quota(self):
        # 7 scenes x 8s = 7 clips x 10 credits = 70; 50/day -> 5 today, 2 later, 2 days
        quota = quota_plan(plan_with_scenes(7), "flow-veo")
        self.assertEqual(quota.clips_total, 7)
        self.assertEqual(quota.credits_total, 70)
        self.assertEqual(quota.clips_today, 5)
        self.assertEqual(quota.clips_later, 2)
        self.assertEqual(quota.days_needed, 2)

    def test_long_scene_needs_multiple_clips(self):
        quota = quota_plan(plan_with_scenes(1, duration=20), "flow-veo")
        self.assertEqual(quota.per_scene_clips, [3])  # ceil(20/8)

    def test_local_provider_no_credits(self):
        quota = quota_plan(plan_with_scenes(4), "comfyui")
        self.assertEqual(quota.credits_total, 0)
        self.assertEqual(quota.clips_today, quota.clips_total)
        self.assertEqual(quota.days_needed, 1)

    def test_custom_daily_credits(self):
        quota = quota_plan(plan_with_scenes(7), "flow-veo", daily_credits=20)
        self.assertEqual(quota.clips_today, 2)
        self.assertEqual(quota.days_needed, 4)  # ceil(70/20)

    def test_unknown_provider_raises(self):
        with self.assertRaises(ValueError):
            quota_plan(plan_with_scenes(1), "nope")


class PromptTests(unittest.TestCase):
    def test_character_sheet_injected(self):
        plan = plan_with_scenes(1)
        prompt = build_scene_prompt(plan.project, plan.project.scenes[0])
        self.assertIn("Bolt", prompt)
        self.assertIn("orange scarf", prompt)
        self.assertIn("true motion", prompt)
        self.assertIn("no poster zoom", prompt)


if __name__ == "__main__":
    unittest.main()
