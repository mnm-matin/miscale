import json
import unittest

from s400_export import S400Measurement


class TestS400ExportReportedFat(unittest.TestCase):
    def test_to_json_includes_app_fat_percent(self):
        m = S400Measurement(mac="AA:BB:CC:DD:EE:FF")
        m.weight_kg = 75.2
        m.impedance_ohm = 544.0
        m.app_fat_percent = 23.1

        obj = json.loads(m.to_json())
        self.assertIn("app_fat_percent", obj)
        self.assertEqual(obj["app_fat_percent"], 23.1)


if __name__ == "__main__":
    unittest.main()
