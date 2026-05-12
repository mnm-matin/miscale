package com.miscale.ble

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Parser for S400 scale objects from MiBeacon payloads.
 * Ported from Python s400_export.py
 */
class S400Parser {

    /**
     * Parse decrypted MiBeacon payload and extract S400 measurements.
     */
    fun parse(payload: ByteArray): S400Measurement? {
        val partials = mutableListOf<S400Partial>()
        var idx = 0

        // Iterate through objects in payload
        while (idx + 3 <= payload.size) {
            val objId = (payload[idx].toInt() and 0xFF) or
                    ((payload[idx + 1].toInt() and 0xFF) shl 8)
            val objLen = payload[idx + 2].toInt() and 0xFF
            val start = idx + 3
            val end = start + objLen

            if (end > payload.size) break

            // S400 object ID is 0x6E16, length is 9 bytes
            if (objId == OBJ_S400 && objLen == 9) {
                val xobj = payload.sliceArray(start until end)
                parseS400Object(xobj)?.let { partials.add(it) }
            }

            idx = end
        }

        return if (partials.isNotEmpty()) mergePartials(partials) else null
    }

    /**
     * Parse a single S400 object (9 bytes).
     *
     * Format:
     * - Byte 0: Profile ID
     * - Bytes 1-4: Packed data (little-endian uint32)
     *   - Bits 0-10: Mass (weight * 10)
     *   - Bits 11-17: Heart rate raw (bpm - 50)
     *   - Bits 18-31: Impedance (* 10)
     * - Bytes 5-8: Device timestamp (little-endian uint32)
     */
    private fun parseS400Object(xobj: ByteArray): S400Partial? {
        if (xobj.size != 9) return null

        val profileId = xobj[0].toInt() and 0xFF

        // Read packed data as unsigned 32-bit integer
        val data = ByteBuffer.wrap(xobj, 1, 4)
            .order(ByteOrder.LITTLE_ENDIAN)
            .int
            .toLong() and 0xFFFFFFFFL

        // Read device timestamp
        val deviceTs = ByteBuffer.wrap(xobj, 5, 4)
            .order(ByteOrder.LITTLE_ENDIAN)
            .int

        if (data == 0L) return null

        // Extract fields from packed data
        val mass = (data and 0x7FF).toInt()           // 11 bits
        val heartRateRaw = ((data shr 11) and 0x7F).toInt()  // 7 bits
        val impedance = (data shr 18).toInt()          // 14 bits

        return S400Partial(
            profileId = profileId,
            deviceTimestamp = deviceTs,
            weightKg = if (mass != 0) mass / 10.0 else null,
            heartRateBpm = if (heartRateRaw in 1..126) heartRateRaw + 50 else null,
            // If mass is present, impedance is high-freq; otherwise it's low-freq
            impedanceOhm = if (impedance != 0 && mass != 0) impedance / 10.0 else null,
            impedanceLowOhm = if (impedance != 0 && mass == 0) impedance / 10.0 else null
        )
    }

    /**
     * Merge multiple S400 partials into a single measurement.
     */
    private fun mergePartials(partials: List<S400Partial>): S400Measurement {
        var measurement = S400Measurement()
        partials.forEach { partial ->
            measurement = measurement.copy(
                profileId = partial.profileId,
                deviceTimestamp = partial.deviceTimestamp,
                weightKg = partial.weightKg ?: measurement.weightKg,
                heartRateBpm = partial.heartRateBpm ?: measurement.heartRateBpm,
                impedanceOhm = partial.impedanceOhm ?: measurement.impedanceOhm,
                impedanceLowOhm = partial.impedanceLowOhm ?: measurement.impedanceLowOhm
            )
        }
        return measurement
    }

    companion object {
        // S400 object ID in MiBeacon
        private const val OBJ_S400 = 0x6E16
    }
}

/**
 * Intermediate representation of a partial S400 measurement.
 */
data class S400Partial(
    val profileId: Int,
    val deviceTimestamp: Int,
    val weightKg: Double?,
    val heartRateBpm: Int?,
    val impedanceOhm: Double?,
    val impedanceLowOhm: Double?
)
