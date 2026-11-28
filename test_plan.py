import unittest

from airnest.api.forecast import SAMPLE_DELHI_WINTER
from airnest.core.models import Home, Member
from airnest.core.plan import build_actions, build_plan, fmt_hour


def home(device="none", fuel="lpg"):
    return Home("1 room / 1RK", 14.0, 2.8, "one_window", fuel, device,
                [Member("Dadi", "elder"), Member("Ravi", "child")])


class PlanTests(unittest.TestCase):
    def test_fmt_hour(self):
        self.assertEqual(fmt_hour(0), "12:00 AM")
        self.assertEqual(fmt_hour(13), "1:00 PM")

    def test_plan_has_all_members_and_reduces(self):
        p = build_plan(home("diy_filter_box"), SAMPLE_DELHI_WINTER)
        self.assertEqual(set(p["impact"]), {"Dadi", "Ravi"})
        self.assertTrue(all(v["reduction_pct"] > 0 for v in p["impact"].values()))

    def test_no_device_suggests_diy_box(self):
        titles = [a.title for a in build_actions(home("none"), SAMPLE_DELHI_WINTER)]
        self.assertTrue(any("DIY" in t for t in titles))

    def test_hazy_day_keeps_windows_shut(self):
        titles = [a.title for a in build_actions(home(), [400.0] * 24)]
        self.assertIn("Keep windows shut today", titles)

    def test_no_cooking_no_cook_routine(self):
        titles = [a.title for a in build_actions(home(fuel="none"), SAMPLE_DELHI_WINTER)]
        self.assertNotIn("Cook-and-clear routine", titles)


if __name__ == "__main__":
    unittest.main()
