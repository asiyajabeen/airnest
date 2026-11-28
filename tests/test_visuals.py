import unittest

from airnest.ui.visuals import (air_scale_html, band_color, band_name, flat,
                                floorplan_svg, member_cards_html, sleeping_corner)


class VisualTests(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(band_name(10), "Good")
        self.assertEqual(band_name(100), "Very poor")
        self.assertEqual(band_name(900), "Severe")
        self.assertTrue(band_color(10).startswith("#"))

    def test_sleeping_corner_avoids_stove_and_door(self):
        # stove top-right, door bottom-left -> top-left is farthest from both
        self.assertEqual(sleeping_corner((310, 40), (60, 230)), "tl")
        # stove top-left, door bottom-right -> top-right or bottom-left, never tl/br
        self.assertIn(sleeping_corner((30, 40), (280, 230)), ("tr", "bl"))

    def test_html_is_escaped(self):
        evil = '<script>alert(1)</script>'
        svg = floorplan_svg(80, [(evil, "child")], "one_window", "none", "lpg", evil)
        cards = member_cards_html(
            {evil: {"before": 60, "after": 30, "reduction_pct": 50, "band_after": "Fair"}},
            {evil: "adult"})
        self.assertNotIn("<script>", svg)
        self.assertNotIn("<script>", cards)

    def test_floorplan_elements(self):
        svg = floorplan_svg(120, [("Dadi", "elder"), ("Ravi", "child")],
                            "windows_sealed", "diy_filter_box", "lpg", "Usual day")
        for text in ("Stove", "Window", "Door", "Filter box", "Safest sleeping corner"):
            self.assertIn(text, svg)
        no_stove = floorplan_svg(20, [("A", "adult")], "one_window", "none", "none", "x")
        self.assertNotIn(">Stove<", no_stove)

    def test_more_pollution_more_particles(self):
        low = floorplan_svg(10, [("A", "adult")], "one_window", "none", "none", "x")
        high = floorplan_svg(200, [("A", "adult")], "one_window", "none", "none", "x")
        self.assertGreater(high.count('class="pm'), low.count('class="pm'))

    def test_scale_pin_and_flat(self):
        self.assertIn("left:", air_scale_html(75))
        self.assertNotIn("\n", flat("<div>\n   <p>a</p>\n</div>"))

    def test_twelve_members_render(self):
        many = [(f"P{i}", "adult") for i in range(12)]
        self.assertIn("<svg", floorplan_svg(50, many, "one_window", "purifier", "lpg", "x"))


if __name__ == "__main__":
    unittest.main()
