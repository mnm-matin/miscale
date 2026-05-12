import json
import unittest

from s400_export import S400Measurement


class TestS400ExportReportedFat(unittest.TestCase):
    def test_to_json_includes_app_fat_percent(self):
        m = S400Measurement(mac="AA:BB:CC:DD:EE:FF")
        m.weight_kg = 72.4
        m.impedance_ohm = 610.0
        m.app_fat_percent = 31.5

        obj = json.loads(m.to_json())
        self.assertIn("app_fat_percent", obj)
        self.assertEqual(obj["app_fat_percent"], 31.5)


if __name__ == "__main__":
    unittest.main()
