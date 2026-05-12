import unittest

from s400_body_composition import UserProfile, compute_s400_body_composition


class TestS400BodyComposition(unittest.TestCase):
    def test_compute_known_synthetic_values(self):
        profile = UserProfile(sex="female", age_years=38, height_cm=165)
        result = compute_s400_body_composition(weight_kg=70.2, impedance_ohm=600.0, profile=profile)

        self.assertEqual(result["user_sex"], "female")
        self.assertEqual(result["user_age_years"], 38)
        self.assertEqual(result["user_height_cm"], 165)

        self.assertAlmostEqual(result["bmi"], 25.8, places=1)
        self.assertEqual(result["bmr_kcal_day"], 1280)
        self.assertAlmostEqual(result["fat_percent"], 35.5, places=1)
        self.assertAlmostEqual(result["water_percent"], 46.1, places=1)
        self.assertAlmostEqual(result["protein_percent"], 14.7, places=1)
        self.assertAlmostEqual(result["muscle_mass_kg"], 42.68, places=2)
        self.assertAlmostEqual(result["bone_mass_kg"], 2.60, places=2)
        self.assertAlmostEqual(result["ideal_weight_kg"], 57.0, places=2)
        self.assertAlmostEqual(result["visceral_fat"], 7.39, places=2)
        self.assertEqual(result["metabolic_age_years"], 52)

        self.assertEqual(result["body_type"], 3)
        self.assertEqual(result["body_type_name"], "thick-set")


if __name__ == "__main__":
    unittest.main()
