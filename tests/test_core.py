import copy, json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import safety, scout, upload
from pipeline.common import load_config, extract_json

CFG = load_config()
GOOD = json.load(open(Path(__file__).resolve().parent.parent / "data" / "sample_script.json"))

class T(unittest.TestCase):
    def test_sample_passes_rules(self):
        self.assertEqual(safety.validate_script(GOOD, CFG), [])
    def test_brand_blocked(self):
        s = copy.deepcopy(GOOD); s["scenes"][0]["say"] = "Hi, I am Bluey! Count with me."
        self.assertTrue(any("blocked" in e for e in safety.validate_script(s, CFG)))
    def test_unsafe_word_blocked_but_substrings_ok(self):
        s = copy.deepcopy(GOOD); s["scenes"][2]["say"] = "This apple is red. Do not be scared!"
        self.assertTrue(any("blocked" in e for e in safety.validate_script(s, CFG)))
        s = copy.deepcopy(GOOD); s["scenes"][2]["say"] = "This apple is red. Hello, red, red!"
        self.assertEqual(safety.validate_script(s, CFG), [])
    def test_count_must_match(self):
        s = copy.deepcopy(GOOD); s["scenes"][1]["say"] = "One, two, three, four stars!"
        self.assertTrue(any("never reaches" in e for e in safety.validate_script(s, CFG)))
        s["scenes"][1]["say"] = "One, two, three, four, five, six stars!"
        self.assertTrue(any("past" in e for e in safety.validate_script(s, CFG)))
    def test_pattern_must_repeat(self):
        s = copy.deepcopy(GOOD); s["scenes"][4]["items"][3] = {"icon": "heart", "color": "pink"}
        self.assertTrue(any("repeating" in e for e in safety.validate_script(s, CFG)))
    def test_bad_icon_and_cta(self):
        s = copy.deepcopy(GOOD); s["scenes"][1]["icon"] = "dragon"
        self.assertTrue(any("icon" in e for e in safety.validate_script(s, CFG)))
        s = copy.deepcopy(GOOD); s["scenes"][5]["say"] = "Please subscribe now."
        self.assertTrue(any("blocked" in e for e in safety.validate_script(s, CFG)))
    def test_ai_review_fails_closed(self):
        import os; os.environ.pop("GEMINI_API_KEY", None)
        orig = safety.ai_review
        safety.ai_review = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
        try:
            ok, why = safety.check(GOOD, CFG, use_ai=True)
        finally:
            safety.ai_review = orig
        self.assertFalse(ok)
    def test_scout_parse(self):
        items = [
            {"snippet": {"title": "a", "publishedAt": "2026-12-10T00:00:00Z"}, "statistics": {"viewCount": "4000"},
             "contentDetails": {"duration": "PT45S"}, "status": {"madeForKids": True}},
            {"snippet": {"title": "long", "publishedAt": "2026-12-10T00:00:00Z"}, "statistics": {"viewCount": "9999999"},
             "contentDetails": {"duration": "PT5M"}, "status": {"madeForKids": True}},
            {"snippet": {"title": "adult", "publishedAt": "2026-12-12T00:00:00Z"}, "statistics": {"viewCount": "900000"},
             "contentDetails": {"duration": "PT30S"}, "status": {"madeForKids": False}}]
        from datetime import datetime, timezone
        rows = scout.parse_videos(items, 10, datetime(2026, 12, 14, tzinfo=timezone.utc))
        self.assertEqual([r["title"] for r in rows], ["a"])
        self.assertEqual(rows[0]["views_per_day"], 1000)
    def test_metadata(self):
        m = upload.build_metadata(GOOD, CFG)
        self.assertTrue(m["status"]["selfDeclaredMadeForKids"])
        self.assertTrue(m["status"]["containsSyntheticMedia"])
        self.assertTrue(m["snippet"]["title"].endswith("#Shorts"))
        self.assertLessEqual(len(m["snippet"]["title"]), 100)
    def test_extract_json(self):
        self.assertEqual(extract_json('```json\n{"a": 1}\n```'), {"a": 1})

if __name__ == "__main__":
    unittest.main()
