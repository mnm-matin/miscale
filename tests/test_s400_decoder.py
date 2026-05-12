import struct
import unittest

from s400_export import _parse_s400_obj


class TestS400Decoder(unittest.TestCase):
    def test_parse_weight_impedance_hr(self):
        profile_id = 1
        weight_kg = 72.3
        heart_rate_bpm = 82
        impedance_ohm = 612.0
        device_ts = 123

        mass_raw = int(round(weight_kg * 10))
        heart_rate_raw = heart_rate_bpm - 50
        impedance_raw = int(round(impedance_ohm * 10))

        data = mass_raw | (heart_rate_raw << 11) | (impedance_raw << 18)
        xobj = struct.pack("<BII", profile_id, data, device_ts)

        out = _parse_s400_obj(xobj)
        self.assertEqual(out["profile_id"], profile_id)
        self.assertEqual(out["device_timestamp"], device_ts)
        self.assertAlmostEqual(out["weight_kg"], weight_kg)
        self.assertAlmostEqual(out["impedance_ohm"], impedance_ohm)
        self.assertEqual(out["heart_rate_bpm"], heart_rate_bpm)

    def test_parse_impedance_low_only(self):
        profile_id = 1
        impedance_low_ohm = 455.0
        device_ts = 456

        mass_raw = 0
        heart_rate_raw = 0
        impedance_raw = int(round(impedance_low_ohm * 10))

        data = mass_raw | (heart_rate_raw << 11) | (impedance_raw << 18)
        xobj = struct.pack("<BII", profile_id, data, device_ts)

        out = _parse_s400_obj(xobj)
        self.assertEqual(out["profile_id"], profile_id)
        self.assertEqual(out["device_timestamp"], device_ts)
        self.assertAlmostEqual(out["impedance_low_ohm"], impedance_low_ohm)
        self.assertNotIn("weight_kg", out)


if __name__ == "__main__":
    unittest.main()
