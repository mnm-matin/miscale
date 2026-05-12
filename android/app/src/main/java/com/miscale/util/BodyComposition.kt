package com.miscale.util

import kotlin.math.pow
import kotlin.math.round

object BodyComposition {

    data class UserProfile(
        val sex: String,
        val ageYears: Int,
        val heightCm: Int
    )

    data class Result(
        val bmi: Double,
        val fatPercent: Double,
        val waterPercent: Double,
        val muscleMassKg: Double,
        val boneMassKg: Double,
        val proteinPercent: Double,
        val visceralFat: Double,
        val metabolicAgeYears: Int,
        val bmrKcalDay: Int,
        val idealWeightKg: Double,
        val bodyType: Int,
        val bodyTypeName: String
    )

    fun compute(weightKg: Double, impedanceOhm: Double, profile: UserProfile): Result {
        val sex = profile.sex.lowercase()
        val fatPercent = fatPercentage(profile.heightCm, weightKg, profile.ageYears, sex, impedanceOhm)
        val waterPercent = waterPercentageFromFat(fatPercent)
        val boneMassKg = boneMass(profile.heightCm, weightKg, profile.ageYears, impedanceOhm, sex)
        val muscleMassKg = muscleMass(weightKg, fatPercent, boneMassKg, sex)
        val proteinPercent = proteinPercentage(weightKg, muscleMassKg, waterPercent)
        val bodyTypeIndex = bodyTypeIndex(profile.ageYears, profile.heightCm, sex, fatPercent, muscleMassKg)

        return Result(
            bmi = roundTo(bmi(profile.heightCm, weightKg), 1),
            fatPercent = roundTo(fatPercent, 1),
            waterPercent = roundTo(waterPercent, 1),
            muscleMassKg = roundTo(muscleMassKg, 2),
            boneMassKg = roundTo(boneMassKg, 2),
            proteinPercent = roundTo(proteinPercent, 1),
            visceralFat = roundTo(visceralFat(profile.heightCm, weightKg, profile.ageYears, sex), 2),
            metabolicAgeYears = round(metabolicAge(profile.heightCm, weightKg, profile.ageYears, impedanceOhm, sex)).toInt(),
            bmrKcalDay = round(bmr(profile.heightCm, weightKg, profile.ageYears, sex)).toInt(),
            idealWeightKg = roundTo(idealWeight(profile.heightCm, sex), 2),
            bodyType = bodyTypeIndex + 1,
            bodyTypeName = BODY_TYPE_NAMES[bodyTypeIndex]
        )
    }

    private fun clamp(value: Double, minValue: Double, maxValue: Double): Double {
        if (value < minValue) return minValue
        if (value > maxValue) return maxValue
        return value
    }

    private fun roundTo(value: Double, decimals: Int): Double {
        val factor = 10.0.pow(decimals)
        return round(value * factor) / factor
    }

    private fun fatPercentageScaleForAge(ageYears: Int, sex: String): List<Double> {
        for (scale in FAT_PERCENTAGE_SCALES) {
            if (ageYears >= scale.minAge && ageYears < scale.maxAge) {
                return if (sex == "female") scale.femaleThresholds else scale.maleThresholds
            }
        }
        return if (sex == "female") FAT_PERCENTAGE_SCALES.last().femaleThresholds else FAT_PERCENTAGE_SCALES.last().maleThresholds
    }

    private fun muscleMassScaleForHeight(heightCm: Int, sex: String): List<Double> {
        for (scale in MUSCLE_MASS_SCALES) {
            val minHeight = if (sex == "female") scale.femaleMinHeight else scale.maleMinHeight
            if (heightCm >= minHeight) {
                return if (sex == "female") scale.femaleThresholds else scale.maleThresholds
            }
        }
        return if (sex == "female") MUSCLE_MASS_SCALES.last().femaleThresholds else MUSCLE_MASS_SCALES.last().maleThresholds
    }

    private fun lbmCoefficient(heightCm: Int, weightKg: Double, ageYears: Int, impedanceOhm: Double): Double {
        var lbm = (heightCm * 9.058 / 100.0) * (heightCm / 100.0)
        lbm += weightKg * 0.32 + 12.226
        lbm -= impedanceOhm * 0.0068
        lbm -= ageYears * 0.0542
        return lbm
    }

    private fun fatPercentage(
        heightCm: Int,
        weightKg: Double,
        ageYears: Int,
        sex: String,
        impedanceOhm: Double
    ): Double {
        val adjust = if (sex == "female") {
            if (ageYears <= 49) 9.25 else 7.25
        } else {
            0.8
        }

        val lbm = lbmCoefficient(heightCm, weightKg, ageYears, impedanceOhm)
        var coefficient = 1.0

        if (sex == "male" && weightKg < 61) {
            coefficient = 0.98
        } else if (sex == "female" && weightKg > 60) {
            coefficient = if (heightCm > 160) coefficient * 1.03 else 0.96
        } else if (sex == "female" && weightKg < 50) {
            coefficient = if (heightCm > 160) coefficient * 1.03 else 1.02
        }

        var fatPercent = (1.0 - (((lbm - adjust) * coefficient) / weightKg)) * 100.0
        if (fatPercent > 63) {
            fatPercent = 75.0
        }

        return clamp(fatPercent, 5.0, 75.0)
    }

    private fun waterPercentageFromFat(fatPercent: Double): Double {
        var waterPercent = (100.0 - fatPercent) * 0.7
        val coefficient = if (waterPercent <= 50) 1.02 else 0.98

        if (waterPercent * coefficient >= 65) {
            waterPercent = 75.0
        }

        return clamp(waterPercent * coefficient, 35.0, 75.0)
    }

    private fun bmi(heightCm: Int, weightKg: Double): Double {
        val heightM = heightCm / 100.0
        return clamp(weightKg / (heightM * heightM), 10.0, 90.0)
    }

    private fun bmr(heightCm: Int, weightKg: Double, ageYears: Int, sex: String): Double {
        var value = if (sex == "male") {
            877.8 + (weightKg * 14.916) - (heightCm * 0.726) - (ageYears * 8.976)
        } else {
            864.6 + (weightKg * 10.2036) - (heightCm * 0.39336) - (ageYears * 6.204)
        }

        if (sex == "male" && value > 2322) {
            value = 5000.0
        } else if (sex != "male" && value > 2996) {
            value = 5000.0
        }

        return clamp(value, 500.0, 10000.0)
    }

    private fun idealWeight(heightCm: Int, sex: String): Double {
        if (sex == "male") {
            return (heightCm - 80) * 0.7
        }
        return (heightCm - 70) * 0.6
    }

    private fun metabolicAge(
        heightCm: Int,
        weightKg: Double,
        ageYears: Int,
        impedanceOhm: Double,
        sex: String
    ): Double {
        val value = if (sex == "male") {
            (heightCm * -0.7471) +
                (weightKg * 0.9161) +
                (ageYears * 0.4184) +
                (impedanceOhm * 0.0517) +
                54.2267
        } else {
            (heightCm * -1.1165) +
                (weightKg * 1.5784) +
                (ageYears * 0.4615) +
                (impedanceOhm * 0.0415) +
                83.2548
        }

        return clamp(value, 15.0, 80.0)
    }

    private fun visceralFat(heightCm: Int, weightKg: Double, ageYears: Int, sex: String): Double {
        val value = if (sex == "female") {
            if (weightKg > (13 - (heightCm * 0.5)) * -1) {
                val subsubcalc = ((heightCm * 1.45) + (heightCm * 0.1158) * heightCm) - 120
                val subcalc = weightKg * 500 / subsubcalc
                (subcalc - 6) + (ageYears * 0.07)
            } else {
                val subcalc = 0.691 + (heightCm * -0.0024) + (heightCm * -0.0024)
                (((heightCm * 0.027) - (subcalc * weightKg)) * -1) + (ageYears * 0.07) - ageYears
            }
        } else if (heightCm < weightKg * 1.6) {
            val subcalc = ((heightCm * 0.4) - (heightCm * (heightCm * 0.0826))) * -1
            ((weightKg * 305) / (subcalc + 48)) - 2.9 + (ageYears * 0.15)
        } else {
            val subcalc = 0.765 + heightCm * -0.0015
            (((heightCm * 0.143) - (weightKg * subcalc)) * -1) + (ageYears * 0.15) - 5.0
        }

        return clamp(value, 1.0, 50.0)
    }

    private fun boneMass(heightCm: Int, weightKg: Double, ageYears: Int, impedanceOhm: Double, sex: String): Double {
        val lbm = lbmCoefficient(heightCm, weightKg, ageYears, impedanceOhm)
        val base = if (sex == "female") 0.245691014 else 0.18016894

        var boneMass = (base - (lbm * 0.05158)) * -1
        if (boneMass > 2.2) {
            boneMass += 0.1
        } else {
            boneMass -= 0.1
        }

        if (sex == "female" && boneMass > 5.1) {
            boneMass = 8.0
        } else if (sex == "male" && boneMass > 5.2) {
            boneMass = 8.0
        }

        return clamp(boneMass, 0.5, 8.0)
    }

    private fun muscleMass(weightKg: Double, fatPercent: Double, boneMassKg: Double, sex: String): Double {
        var muscleMass = weightKg - ((fatPercent * 0.01) * weightKg) - boneMassKg

        if (sex == "female" && muscleMass >= 84) {
            muscleMass = 120.0
        } else if (sex == "male" && muscleMass >= 93.5) {
            muscleMass = 120.0
        }

        return clamp(muscleMass, 10.0, 120.0)
    }

    private fun proteinPercentage(weightKg: Double, muscleMassKg: Double, waterPercent: Double): Double {
        val proteinPercent = (muscleMassKg / weightKg) * 100.0 - waterPercent
        return clamp(proteinPercent, 5.0, 32.0)
    }

    private fun bodyTypeIndex(
        ageYears: Int,
        heightCm: Int,
        sex: String,
        fatPercent: Double,
        muscleMassKg: Double
    ): Int {
        val fatScale = fatPercentageScaleForAge(ageYears, sex)
        val factor = if (fatPercent > fatScale[2]) {
            0
        } else if (fatPercent < fatScale[1]) {
            2
        } else {
            1
        }

        val muscleScale = muscleMassScaleForHeight(heightCm, sex)
        if (muscleMassKg > muscleScale[1]) {
            return 2 + (factor * 3)
        }
        if (muscleMassKg < muscleScale[0]) {
            return factor * 3
        }
        return 1 + (factor * 3)
    }

    private data class FatScale(
        val minAge: Int,
        val maxAge: Int,
        val femaleThresholds: List<Double>,
        val maleThresholds: List<Double>
    )

    private data class MuscleScale(
        val maleMinHeight: Int,
        val femaleMinHeight: Int,
        val femaleThresholds: List<Double>,
        val maleThresholds: List<Double>
    )

    private val BODY_TYPE_NAMES = listOf(
        "obese",
        "overweight",
        "thick-set",
        "lack-exercise",
        "balanced",
        "balanced-muscular",
        "skinny",
        "balanced-skinny",
        "skinny-muscular"
    )

    private val FAT_PERCENTAGE_SCALES = listOf(
        FatScale(0, 12, listOf(12.0, 21.0, 30.0, 34.0), listOf(7.0, 16.0, 25.0, 30.0)),
        FatScale(12, 14, listOf(15.0, 24.0, 33.0, 37.0), listOf(7.0, 16.0, 25.0, 30.0)),
        FatScale(14, 16, listOf(18.0, 27.0, 36.0, 40.0), listOf(7.0, 16.0, 25.0, 30.0)),
        FatScale(16, 18, listOf(20.0, 28.0, 37.0, 41.0), listOf(7.0, 16.0, 25.0, 30.0)),
        FatScale(18, 40, listOf(21.0, 28.0, 35.0, 40.0), listOf(11.0, 17.0, 22.0, 27.0)),
        FatScale(40, 60, listOf(22.0, 29.0, 36.0, 41.0), listOf(12.0, 18.0, 23.0, 28.0)),
        FatScale(60, 100, listOf(23.0, 30.0, 37.0, 42.0), listOf(14.0, 20.0, 25.0, 30.0))
    )

    private val MUSCLE_MASS_SCALES = listOf(
        MuscleScale(170, 160, listOf(36.5, 42.6), listOf(49.4, 59.5)),
        MuscleScale(160, 150, listOf(32.9, 37.6), listOf(44.0, 52.5)),
        MuscleScale(0, 0, listOf(29.1, 34.8), listOf(38.5, 46.6))
    )
}