import unittest

from s400_body_composition import UserProfile, compute_s400_body_composition


class TestS400BodyComposition(unittest.TestCase):
    def test_compute_known_values_male_26_172(self):
        profile = UserProfile(sex="male", age_years=26, height_cm=172)
        result = compute_s400_body_composition(weight_kg=75.4, impedance_ohm=565.8, profile=profile)

        self.assertEqual(result["user_sex"], "male")
        self.assertEqual(result["user_age_years"], 26)
        self.assertEqual(result["user_height_cm"], 172)

        self.assertAlmostEqual(result["bmi"], 25.5, places=1)
        self.assertEqual(result["bmr_kcal_day"], 1644)
        self.assertAlmostEqual(result["fat_percent"], 24.3, places=1)
        self.assertAlmostEqual(result["water_percent"], 51.9, places=1)
        self.assertAlmostEqual(result["protein_percent"], 19.9, places=1)
        self.assertAlmostEqual(result["muscle_mass_kg"], 54.19, places=2)
        self.assertAlmostEqual(result["bone_mass_kg"], 2.91, places=2)
        self.assertAlmostEqual(result["ideal_weight_kg"], 64.4, places=2)
        self.assertAlmostEqual(result["visceral_fat"], 12.53, places=2)
        self.assertEqual(result["metabolic_age_years"], 35)

        self.assertEqual(result["body_type"], 2)
        self.assertEqual(result["body_type_name"], "overweight")


if __name__ == "__main__":
    unittest.main()
