import json
import unittest
from pathlib import Path
from validate import validate


class Intake(unittest.TestCase):
    def test_format(self):
        raw = Path("example.json").read_text()
        self.assertEqual(validate(Path("example-series.json").read_text()), "ready")
        self.assertEqual(validate(raw), "ready")
        self.assertEqual(validate("```json\n" + raw + "```"), "ready")
        self.assertRaises(ValueError, validate, '{"a":1,"a":2}')
        self.assertRaises(ValueError, validate, raw.replace("1.2,", "NaN,"))

    def test_untrusted(self):
        data = json.loads(Path("example.json").read_text())
        data["paper"]["observations"][0]["unit"] = "K/s"
        self.assertEqual(validate(json.dumps(data)), "unit")
        data["paper"]["private"] = "omitted"
        self.assertEqual(validate(json.dumps(data)), "schema")
        data["credit"]["contributor"] = "other"
        self.assertEqual(validate(json.dumps(data)), "credit")
