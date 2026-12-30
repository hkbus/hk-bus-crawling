import unittest

from crawling.mergeStopList import apply_stop_name_errata


class StopNameTest(unittest.TestCase):

  def setUp(self):
    self.stops = {
      "37477DA2524EA566": {
        "name": {
          "en": "YEW CHUNG COLLEGE OF EARLY CHIRDHOOD EDUCATION",
          "zh": "耀中幼教學院"}},
      "K52A-U015": {
        "name": {
          "en": "LR Tuen Mun Stop ",
          "zh": "輕鐵屯門站 "}}}

  def test_known_names_only(self):
    self.stops["other"] = {"name": {"en": "LR Tuen Mun Stop "}}
    with self.assertNoLogs("crawling.mergeStopList", level="WARNING"):
      apply_stop_name_errata(self.stops)
    college = self.stops["37477DA2524EA566"]["name"]
    self.assertEqual(
      college["en"], "YEW CHUNG COLLEGE OF EARLY CHILDHOOD EDUCATION")
    self.assertEqual(college["zh"], "耀中幼教學院")
    self.assertEqual(self.stops["K52A-U015"]["name"], {
      "en": "LR Tuen Mun Stop", "zh": "輕鐵屯門站"})
    self.assertEqual(self.stops["other"]["name"]["en"], "LR Tuen Mun Stop ")

  def test_changed_or_missing_stop_warns_without_overwriting(self):
    del self.stops["K52A-U015"]
    self.stops["37477DA2524EA566"]["name"]["en"] = "NEW NAME"
    with self.assertLogs("crawling.mergeStopList", level="WARNING") as logs:
      apply_stop_name_errata(self.stops)
    self.assertEqual(self.stops["37477DA2524EA566"]["name"]["en"], "NEW NAME")
    self.assertNotIn("K52A-U015", self.stops)
    self.assertIn("K52A-U015", " ".join(logs.output))
    self.assertIn("37477DA2524EA566", " ".join(logs.output))
