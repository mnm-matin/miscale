package com.miscale.data

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "measurements")
data class MeasurementEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,

    val scaleMac: String,
    val profileId: Int,
    val weightKg: Double,
    val impedanceOhm: Double?,
    val impedanceLowOhm: Double?,
    val heartRateBpm: Int?,
    val deviceTimestamp: Int?,

    // Body composition
    val bmi: Double?,
    val fatPercent: Double?,
    val waterPercent: Double?,
    val muscleMassKg: Double?,
    val boneMassKg: Double?,
    val proteinPercent: Double?,
    val visceralFat: Double?,
    val metabolicAgeYears: Int?,
    val bmrKcalDay: Int?,
    val idealWeightKg: Double?,
    val bodyType: Int?,
    val bodyTypeName: String?,

    // User profile at measurement time
    val userSex: String?,
    val userAgeYears: Int?,
    val userHeightCm: Int?,

    val timestamp: Long,  // Unix timestamp (seconds)
    val isSynced: Boolean = false,
    val serverMeasurementId: Int? = null
)
