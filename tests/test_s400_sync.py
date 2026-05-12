import unittest

from s400_export import S400Measurement
from s400_sync import measurement_to_payload


class TestS400Sync(unittest.TestCase):
    def test_payload_includes_profile_from_body_composition(self):
        measurement = S400Measurement(mac="AA:BB:CC:DD:EE:FF", profile_id=1)
        measurement.weight_kg = 72.4
        measurement.impedance_ohm = 610.0
        measurement.heart_rate_bpm = 82
        measurement.last_seen_unix = 1_765_000_000
        measurement.body_composition = {
            "user_sex": "female",
            "user_age_years": 38,
            "user_height_cm": 165,
            "bmi": 26.6,
            "fat_percent": 31.5,
        }

        payload = measurement_to_payload(measurement)

        self.assertEqual(payload["scale_mac"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(payload["body_composition"]["fat_percent"], 31.5)
        self.assertEqual(
            payload["user_profile"],
            {"sex": "female", "age_years": 38, "height_cm": 165},
        )


if __name__ == "__main__":
    unittest.main()