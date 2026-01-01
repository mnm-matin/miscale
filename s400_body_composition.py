from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


SexLiteral = Literal["male", "female"]


BODY_TYPE_NAMES: list[str] = [
    "obese",
    "overweight",
    "thick-set",
    "lack-exerscise",
    "balanced",
    "balanced-muscular",
    "skinny",
    "balanced-skinny",
    "skinny-muscular",
]


@dataclass(frozen=True)
class UserProfile:
    sex: SexLiteral
    age_years: int
    height_cm: int


def _clamp(value: float, min_value: float, max_value: float) -> float:
    if value < min_value:
        return float(min_value)
    if value > max_value:
        return float(max_value)
    return float(value)


# Threshold tables used for body type classification (not for fat% computation).
_FAT_PERCENTAGE_SCALES: list[tuple[int, int, list[float], list[float]]] = [
    # (min_age, max_age, female_thresholds, male_thresholds)
    (0, 12, [12.0, 21.0, 30.0, 34.0], [7.0, 16.0, 25.0, 30.0]),
    (12, 14, [15.0, 24.0, 33.0, 37.0], [7.0, 16.0, 25.0, 30.0]),
    (14, 16, [18.0, 27.0, 36.0, 40.0], [7.0, 16.0, 25.0, 30.0]),
    (16, 18, [20.0, 28.0, 37.0, 41.0], [7.0, 16.0, 25.0, 30.0]),
    (18, 40, [21.0, 28.0, 35.0, 40.0], [11.0, 17.0, 22.0, 27.0]),
    (40, 60, [22.0, 29.0, 36.0, 41.0], [12.0, 18.0, 23.0, 28.0]),
    (60, 100, [23.0, 30.0, 37.0, 42.0], [14.0, 20.0, 25.0, 30.0]),
]


_MUSCLE_MASS_SCALES: list[tuple[dict[SexLiteral, int], dict[SexLiteral, list[float]]]] = [
    (
        {"male": 170, "female": 160},
        {"female": [36.5, 42.6], "male": [49.4, 59.5]},
    ),
    (
        {"male": 160, "female": 150},
        {"female": [32.9, 37.6], "male": [44.0, 52.5]},
    ),
    (
        {"male": 0, "female": 0},
        {"female": [29.1, 34.8], "male": [38.5, 46.6]},
    ),
]


def _fat_percentage_scale_for_age(age_years: int, sex: SexLiteral) -> list[float]:
    for min_age, max_age, female, male in _FAT_PERCENTAGE_SCALES:
        if min_age <= age_years < max_age:
            return female if sex == "female" else male
    # Fallback (shouldn't happen for normal ages)
    return _FAT_PERCENTAGE_SCALES[-1][2] if sex == "female" else _FAT_PERCENTAGE_SCALES[-1][3]


def _muscle_mass_scale_for_height(height_cm: int, sex: SexLiteral) -> list[float]:
    for mins, thresholds in _MUSCLE_MASS_SCALES:
        if height_cm >= mins[sex]:
            return thresholds[sex]
    return _MUSCLE_MASS_SCALES[-1][1][sex]


def _lbm_coefficient(height_cm: int, weight_kg: float, age_years: int, impedance_ohm: float) -> float:
    lbm = (height_cm * 9.058 / 100.0) * (height_cm / 100.0)
    lbm += weight_kg * 0.32 + 12.226
    lbm -= impedance_ohm * 0.0068
    lbm -= age_years * 0.0542
    return float(lbm)


def _fat_percentage(
    *,
    height_cm: int,
    weight_kg: float,
    age_years: int,
    sex: SexLiteral,
    impedance_ohm: float,
) -> float:
    adjust = 0.8
    if sex == "female":
        adjust = 9.25 if age_years <= 49 else 7.25

    lbm = _lbm_coefficient(height_cm, weight_kg, age_years, impedance_ohm)
    coefficient = 1.0

    if sex == "male" and weight_kg < 61:
        coefficient = 0.98
    elif sex == "female" and weight_kg > 60:
        if height_cm > 160:
            coefficient *= 1.03
        else:
            coefficient = 0.96
    elif sex == "female" and weight_kg < 50:
        if height_cm > 160:
            coefficient *= 1.03
        else:
            coefficient = 1.02

    fat_pct = (1.0 - (((lbm - adjust) * coefficient) / weight_kg)) * 100.0
    if fat_pct > 63:
        fat_pct = 75

    return _clamp(fat_pct, 5, 75)


def _water_percentage_from_fat(fat_pct: float) -> float:
    water_pct = (100.0 - fat_pct) * 0.7
    coefficient = 1.02 if water_pct <= 50 else 0.98

    if water_pct * coefficient >= 65:
        water_pct = 75

    return _clamp(water_pct * coefficient, 35, 75)


def _bmi(height_cm: int, weight_kg: float) -> float:
    height_m = height_cm / 100.0
    return _clamp(weight_kg / (height_m * height_m), 10, 90)


def _bmr(height_cm: int, weight_kg: float, age_years: int, sex: SexLiteral) -> float:
    if sex == "male":
        bmr = 877.8 + (weight_kg * 14.916) - (height_cm * 0.726) - (age_years * 8.976)
        if bmr > 2322:
            bmr = 5000
    else:
        bmr = 864.6 + (weight_kg * 10.2036) - (height_cm * 0.39336) - (age_years * 6.204)
        if bmr > 2996:
            bmr = 5000

    return _clamp(bmr, 500, 10000)


def _ideal_weight(height_cm: int, sex: SexLiteral) -> float:
    if sex == "male":
        return (height_cm - 80) * 0.7
    return (height_cm - 70) * 0.6


def _metabolic_age(
    height_cm: int, weight_kg: float, age_years: int, impedance_ohm: float, sex: SexLiteral
) -> float:
    if sex == "male":
        ma = (
            (height_cm * -0.7471)
            + (weight_kg * 0.9161)
            + (age_years * 0.4184)
            + (impedance_ohm * 0.0517)
            + 54.2267
        )
    else:
        ma = (
            (height_cm * -1.1165)
            + (weight_kg * 1.5784)
            + (age_years * 0.4615)
            + (impedance_ohm * 0.0415)
            + 83.2548
        )

    return _clamp(ma, 15, 80)


def _visceral_fat(height_cm: int, weight_kg: float, age_years: int, sex: SexLiteral) -> float:
    if sex == "female":
        if weight_kg > (13 - (height_cm * 0.5)) * -1:
            subsubcalc = ((height_cm * 1.45) + (height_cm * 0.1158) * height_cm) - 120
            subcalc = weight_kg * 500 / subsubcalc
            vfal = (subcalc - 6) + (age_years * 0.07)
        else:
            subcalc = 0.691 + (height_cm * -0.0024) + (height_cm * -0.0024)
            vfal = (((height_cm * 0.027) - (subcalc * weight_kg)) * -1) + (age_years * 0.07) - age_years
    elif height_cm < weight_kg * 1.6:
        subcalc = ((height_cm * 0.4) - (height_cm * (height_cm * 0.0826))) * -1
        vfal = ((weight_kg * 305) / (subcalc + 48)) - 2.9 + (age_years * 0.15)
    else:
        subcalc = 0.765 + height_cm * -0.0015
        vfal = (((height_cm * 0.143) - (weight_kg * subcalc)) * -1) + (age_years * 0.15) - 5.0

    return _clamp(vfal, 1, 50)


def _bone_mass(height_cm: int, weight_kg: float, age_years: int, impedance_ohm: float, sex: SexLiteral) -> float:
    lbm = _lbm_coefficient(height_cm, weight_kg, age_years, impedance_ohm)
    base = 0.245691014 if sex == "female" else 0.18016894

    bone_mass = (base - (lbm * 0.05158)) * -1
    if bone_mass > 2.2:
        bone_mass += 0.1
    else:
        bone_mass -= 0.1

    if sex == "female" and bone_mass > 5.1:
        bone_mass = 8
    elif sex == "male" and bone_mass > 5.2:
        bone_mass = 8

    return _clamp(bone_mass, 0.5, 8)


def _muscle_mass(weight_kg: float, fat_pct: float, bone_mass_kg: float, sex: SexLiteral) -> float:
    muscle_mass = weight_kg - ((fat_pct * 0.01) * weight_kg) - bone_mass_kg

    if sex == "female" and muscle_mass >= 84:
        muscle_mass = 120
    elif sex == "male" and muscle_mass >= 93.5:
        muscle_mass = 120

    return _clamp(muscle_mass, 10, 120)


def _protein_percentage(weight_kg: float, muscle_mass_kg: float, water_pct: float) -> float:
    protein_pct = (muscle_mass_kg / weight_kg) * 100.0
    protein_pct -= water_pct
    return _clamp(protein_pct, 5, 32)


def _body_type_index(age_years: int, height_cm: int, sex: SexLiteral, fat_pct: float, muscle_mass_kg: float) -> int:
    fat_scale = _fat_percentage_scale_for_age(age_years, sex)
    if fat_pct > fat_scale[2]:
        factor = 0
    elif fat_pct < fat_scale[1]:
        factor = 2
    else:
        factor = 1

    muscle_scale = _muscle_mass_scale_for_height(height_cm, sex)
    if muscle_mass_kg > muscle_scale[1]:
        return 2 + (factor * 3)
    if muscle_mass_kg < muscle_scale[0]:
        return factor * 3
    return 1 + (factor * 3)


def compute_s400_body_composition(
    *,
    weight_kg: float,
    impedance_ohm: float,
    profile: UserProfile,
) -> dict:
    fat_pct = _fat_percentage(
        height_cm=profile.height_cm,
        weight_kg=weight_kg,
        age_years=profile.age_years,
        sex=profile.sex,
        impedance_ohm=impedance_ohm,
    )
    water_pct = _water_percentage_from_fat(fat_pct)
    bone_mass_kg = _bone_mass(profile.height_cm, weight_kg, profile.age_years, impedance_ohm, profile.sex)
    muscle_mass_kg = _muscle_mass(weight_kg, fat_pct, bone_mass_kg, profile.sex)
    protein_pct = _protein_percentage(weight_kg, muscle_mass_kg, water_pct)

    body_type_idx = _body_type_index(profile.age_years, profile.height_cm, profile.sex, fat_pct, muscle_mass_kg)

    return {
        "user_sex": profile.sex,
        "user_age_years": profile.age_years,
        "user_height_cm": profile.height_cm,
        "bmi": round(_bmi(profile.height_cm, weight_kg), 1),
        "ideal_weight_kg": round(_ideal_weight(profile.height_cm, profile.sex), 2),
        "bmr_kcal_day": int(round(_bmr(profile.height_cm, weight_kg, profile.age_years, profile.sex), 0)),
        "fat_percent": round(fat_pct, 1),
        "water_percent": round(water_pct, 1),
        "protein_percent": round(protein_pct, 1),
        "muscle_mass_kg": round(muscle_mass_kg, 2),
        "bone_mass_kg": round(bone_mass_kg, 2),
        "visceral_fat": round(_visceral_fat(profile.height_cm, weight_kg, profile.age_years, profile.sex), 2),
        "metabolic_age_years": int(
            round(_metabolic_age(profile.height_cm, weight_kg, profile.age_years, impedance_ohm, profile.sex), 0)
        ),
        "body_type": body_type_idx + 1,
        "body_type_name": BODY_TYPE_NAMES[body_type_idx],
    }
