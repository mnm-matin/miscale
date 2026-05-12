package com.miscale.data

import retrofit2.Response
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.Header
import retrofit2.http.POST

/**
 * API service for communicating with the Mi Scale server.
 */
interface ApiService {

    @POST("api/measurements")
    suspend fun postMeasurement(
        @Header("X-API-Key") apiKey: String,
        @Body measurement: MeasurementRequest
    ): Response<MeasurementResponse>

    companion object {
        fun create(baseUrl: String): ApiService {
            val retrofit = Retrofit.Builder()
                .baseUrl(baseUrl.trimEnd('/') + "/")
                .addConverterFactory(GsonConverterFactory.create())
                .build()
            return retrofit.create(ApiService::class.java)
        }
    }
}

data class MeasurementRequest(
    val scale_mac: String,
    val profile_id: Int?,
    val weight_kg: Double,
    val impedance_ohm: Double?,
    val impedance_low_ohm: Double?,
    val heart_rate_bpm: Int?,
    val device_timestamp: Int?,
    val timestamp: Long,
    val body_composition: BodyCompositionRequest?,
    val user_profile: UserProfileRequest?
)

data class BodyCompositionRequest(
    val bmi: Double?,
    val fat_percent: Double?,
    val water_percent: Double?,
    val muscle_mass_kg: Double?,
    val bone_mass_kg: Double?,
    val protein_percent: Double?,
    val visceral_fat: Double?,
    val metabolic_age_years: Int?,
    val bmr_kcal_day: Int?,
    val ideal_weight_kg: Double?,
    val body_type: Int?,
    val body_type_name: String?
)

data class UserProfileRequest(
    val sex: String?,
    val age_years: Int?,
    val height_cm: Int?
)

data class MeasurementResponse(
    val id: Int,
    val scale_mac: String,
    val weight_kg: Double,
    val created_at: String
)
