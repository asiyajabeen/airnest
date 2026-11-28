import os
import unittest

from airnest.llm.explain import build_prompt, explain, fallback_explanation, validate_reply


class LLMTests(unittest.TestCase):
    def test_validate_ok_and_bad(self):
        ok = {"summary": "a", "kid_note": "b", "elder_note": "c"}
        self.assertEqual(validate_reply(ok)["summary"], "a")
        with self.assertRaises(ValueError):
            validate_reply({"summary": "a"})
        with self.assertRaises(ValueError):
            validate_reply([])

    def test_no_key_uses_fallback(self):
        os.environ.pop("GEMINI_API_KEY", None)
        out = explain({"cleanest_start": 13, "outdoor_band": "Severe"})
        self.assertEqual(out, fallback_explanation({"cleanest_start": 13, "outdoor_band": "Severe"}))

    def test_prompt_forbids_invention(self):
        p = build_prompt({"x": 1}, "Hindi")
        self.assertIn("Never invent", p)
        self.assertIn("Hindi", p)


if __name__ == "__main__":
    unittest.main()
