import unittest

from airnest.api.forecast import SAMPLE_DELHI_WINTER, build_url, parse_pm25
from airnest.core.indoor_model import baseline_and_plan, simulate_day, step_concentration
from airnest.core.models import Home, Member, ValidationError
from airnest.core.risk import category, impact_summary, percent_reduction, person_exposure
from airnest.core.windows import cleanest_window, ventilation_hours, worst_hours


def make_home(device="none", vent="one_window", fuel="lpg", n=3):
    members = [Member("Asha", "adult"), Member("Dadi", "elder"), Member("Ravi", "child")][:n]
    return Home("1 room / 1RK", 14.0, 2.8, vent, fuel, device, members)


class ModelTests(unittest.TestCase):
    def test_steady_state_no_sources(self):
        c = 0.0
        for _ in range(100):
            c = step_concentration(c, 100.0, 0.5, 40.0)
        expected = 0.5 * 0.7 * 100 / (0.5 + 0.2)
        self.assertAlmostEqual(c, expected, places=3)

    def test_filter_lowers_concentration(self):
        a = step_concentration(100, 100, 0.5, 40.0, cadr_m3h=0)
        b = step_concentration(100, 100, 0.5, 40.0, cadr_m3h=250)
        self.assertLess(b, a)

    def test_source_raises_concentration(self):
        a = step_concentration(50, 50, 0.5, 40.0)
        b = step_concentration(50, 50, 0.5, 40.0, source_ug_per_h=60000)
        self.assertGreater(b, a)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValidationError):
            step_concentration(-1, 10, 0.5, 40)
        with self.assertRaises(ValidationError):
            step_concentration(1, 10, 0.5, 0)

    def test_simulate_day_length_and_validation(self):
        home = make_home()
        self.assertEqual(len(simulate_day(home, SAMPLE_DELHI_WINTER)), 24)
        with self.assertRaises(ValidationError):
            simulate_day(home, [1.0] * 23)

    def test_induction_cleaner_than_lpg(self):
        lpg = simulate_day(make_home(fuel="lpg"), SAMPLE_DELHI_WINTER)
        ind = simulate_day(make_home(fuel="induction"), SAMPLE_DELHI_WINTER)
        self.assertLess(sum(ind), sum(lpg))

    def test_plan_beats_baseline(self):
        home = make_home(device="diy_filter_box")
        hrs = ventilation_hours(SAMPLE_DELHI_WINTER)
        r = baseline_and_plan(home, SAMPLE_DELHI_WINTER, hrs)
        self.assertLess(sum(r["plan"]), sum(r["baseline"]))


class WindowTests(unittest.TestCase):
    def test_cleanest_is_afternoon(self):
        start, mean = cleanest_window(SAMPLE_DELHI_WINTER, 2)
        self.assertIn(start, (13, 14))
        self.assertLess(mean, 100)

    def test_ventilation_respects_ceiling(self):
        self.assertEqual(ventilation_hours([300.0] * 24), set())

    def test_worst_hours_sorted(self):
        w = worst_hours(SAMPLE_DELHI_WINTER, 4)
        self.assertEqual(w, sorted(w))
        self.assertEqual(len(w), 4)

    def test_bad_length(self):
        with self.assertRaises(ValidationError):
            cleanest_window([1.0] * 24, 0)


class RiskTests(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(category(10), "Good")
        self.assertEqual(category(50), "Poor")
        self.assertEqual(category(200), "Severe")

    def test_n95_reduces_exposure(self):
        m = Member("Ravi", "child")
        indoor = [20.0] * 24
        outdoor = [200.0] * 24
        a = person_exposure(m, indoor, outdoor, [8, 9])
        b = person_exposure(m, indoor, outdoor, [8, 9], wears_n95_outside=True)
        self.assertLess(b, a)

    def test_percent_reduction(self):
        self.assertEqual(percent_reduction(100, 60), 40.0)
        self.assertEqual(percent_reduction(0, 5), 0.0)
        self.assertEqual(percent_reduction(50, 80), 0.0)

    def test_impact_summary(self):
        home = make_home(device="diy_filter_box")
        hrs = ventilation_hours(SAMPLE_DELHI_WINTER)
        sims = baseline_and_plan(home, SAMPLE_DELHI_WINTER, hrs)
        res = impact_summary(home.members, sims, SAMPLE_DELHI_WINTER,
                             plan_outdoor_hours=[14], naive_outdoor_hours=[8, 9, 10])
        self.assertEqual(set(res), {"Asha", "Dadi", "Ravi"})
        self.assertGreater(res["Dadi"]["reduction_pct"], 0)


class ValidationTests(unittest.TestCase):
    def test_home_rules(self):
        with self.assertRaises(ValidationError):
            Home("Palace", 14, 2.8, "one_window", "lpg", "none", [Member("A", "adult")])
        with self.assertRaises(ValidationError):
            Home("1BHK", 14, 2.8, "one_window", "lpg", "none", [])
        with self.assertRaises(ValidationError):
            Member("", "adult")
        with self.assertRaises(ValidationError):
            Member("A", "robot")


class ForecastTests(unittest.TestCase):
    def test_parse_fills_gaps(self):
        vals = [None] + [10.0] * 23
        out = parse_pm25({"hourly": {"pm2_5": vals}})
        self.assertEqual(len(out), 24)
        self.assertEqual(out[0], 10.0)

    def test_parse_bad_shape(self):
        with self.assertRaises(ValidationError):
            parse_pm25({})
        with self.assertRaises(ValidationError):
            parse_pm25({"hourly": {"pm2_5": [1.0] * 5}})

    def test_url(self):
        self.assertIn("latitude=28.6", build_url(28.6, 77.2))
        with self.assertRaises(ValidationError):
            build_url(100, 0)


if __name__ == "__main__":
    unittest.main()
