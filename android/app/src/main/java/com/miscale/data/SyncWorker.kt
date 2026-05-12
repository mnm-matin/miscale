package com.miscale.data

import android.content.Context
import android.util.Log
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.miscale.MiScaleApp
import java.util.concurrent.TimeUnit

/**
 * Background worker that syncs unsynced measurements to the server.
 */
class SyncWorker(
    context: Context,
    params: WorkerParameters
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val app = applicationContext as MiScaleApp
        val settingsRepo = app.settingsRepository
        val measurementDao = app.database.measurementDao()

        val serverUrl = settingsRepo.getServerUrl()
        val apiKey = settingsRepo.getApiKey()

        if (serverUrl.isNullOrBlank() || apiKey.isNullOrBlank()) {
            Log.d(TAG, "Server not configured, skipping sync")
            return Result.success()
        }

        val unsynced = measurementDao.getUnsyncedMeasurements()
        if (unsynced.isEmpty()) {
            Log.d(TAG, "No unsynced measurements")
            return Result.success()
        }

        Log.d(TAG, "Syncing ${unsynced.size} measurements")

        val apiService = ApiService.create(serverUrl)
        var allSynced = true

        for (measurement in unsynced) {
            try {
                val request = MeasurementRequest(
                    scale_mac = measurement.scaleMac,
                    profile_id = measurement.profileId,
                    weight_kg = measurement.weightKg,
                    impedance_ohm = measurement.impedanceOhm,
                    impedance_low_ohm = measurement.impedanceLowOhm,
                    heart_rate_bpm = measurement.heartRateBpm,
                    device_timestamp = measurement.deviceTimestamp,
                    timestamp = measurement.timestamp,
                    body_composition = if (measurement.bmi != null) {
                        BodyCompositionRequest(
                            bmi = measurement.bmi,
                            fat_percent = measurement.fatPercent,
                            water_percent = measurement.waterPercent,
                            muscle_mass_kg = measurement.muscleMassKg,
                            bone_mass_kg = measurement.boneMassKg,
                            protein_percent = measurement.proteinPercent,
                            visceral_fat = measurement.visceralFat,
                            metabolic_age_years = measurement.metabolicAgeYears,
                            bmr_kcal_day = measurement.bmrKcalDay,
                            ideal_weight_kg = measurement.idealWeightKg,
                            body_type = measurement.bodyType,
                            body_type_name = measurement.bodyTypeName
                        )
                    } else null,
                    user_profile = if (measurement.userSex != null) {
                        UserProfileRequest(
                            sex = measurement.userSex,
                            age_years = measurement.userAgeYears,
                            height_cm = measurement.userHeightCm
                        )
                    } else null
                )

                val response = apiService.postMeasurement(apiKey, request)
                if (response.isSuccessful) {
                    val serverId = response.body()?.id
                    if (serverId != null) {
                        measurementDao.markSynced(measurement.id, serverId)
                        Log.d(TAG, "Synced measurement ${measurement.id} -> server id $serverId")
                    }
                } else {
                    Log.w(TAG, "Failed to sync measurement ${measurement.id}: ${response.code()}")
                    allSynced = false
                }
            } catch (e: Exception) {
                Log.e(TAG, "Error syncing measurement ${measurement.id}", e)
                allSynced = false
            }
        }

        return if (allSynced) Result.success() else Result.retry()
    }

    companion object {
        private const val TAG = "SyncWorker"
        private const val WORK_NAME = "sync_measurements"

        fun enqueue(context: Context) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build()

            val request = OneTimeWorkRequestBuilder<SyncWorker>()
                .setConstraints(constraints)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 1, TimeUnit.MINUTES)
                .build()

            WorkManager.getInstance(context)
                .enqueueUniqueWork(WORK_NAME, ExistingWorkPolicy.REPLACE, request)
        }
    }
}
