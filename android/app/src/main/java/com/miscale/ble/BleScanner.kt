package com.miscale.ble

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.ParcelUuid
import android.util.Log
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import java.util.UUID

/**
 * BLE scanner for Mi Scale S400.
 * Scans for MiBeacon (0xFE95) advertisements and decrypts them.
 */
class BleScanner(
    private val context: Context,
    private val decryptor: MiBeaconDecryptor,
    private val parser: S400Parser
) {
    private val bluetoothManager = context.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
    private val bluetoothAdapter: BluetoothAdapter? = bluetoothManager.adapter
    private val scanner: BluetoothLeScanner? get() = bluetoothAdapter?.bluetoothLeScanner

    /**
     * Start scanning for Mi Scale measurements.
     * Returns a Flow that emits S400Measurement objects as they are received.
     */
    @SuppressLint("MissingPermission")
    fun startScanning(): Flow<S400Measurement> = callbackFlow {
        val callback = object : ScanCallback() {
            override fun onScanResult(callbackType: Int, result: ScanResult) {
                processScanResult(result)?.let { measurement ->
                    trySend(measurement)
                }
            }

            override fun onBatchScanResults(results: List<ScanResult>) {
                results.forEach { result ->
                    processScanResult(result)?.let { measurement ->
                        trySend(measurement)
                    }
                }
            }

            override fun onScanFailed(errorCode: Int) {
                Log.e(TAG, "Scan failed with error code: $errorCode")
            }
        }

        val filter = ScanFilter.Builder()
            .setServiceData(MIBEACON_SERVICE_UUID, null)
            .build()

        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .setReportDelay(0)
            .build()

        Log.d(TAG, "Starting BLE scan for MiBeacon service")
        scanner?.startScan(listOf(filter), settings, callback)

        awaitClose {
            Log.d(TAG, "Stopping BLE scan")
            scanner?.stopScan(callback)
        }
    }

    private fun processScanResult(result: ScanResult): S400Measurement? {
        val serviceData = result.scanRecord?.serviceData ?: return null
        val miBeaconData = serviceData[MIBEACON_SERVICE_UUID] ?: return null

        return try {
            val deviceAddress = result.device.address
            val decrypted = decryptor.decrypt(miBeaconData, deviceAddress)
            if (decrypted.isEmpty()) return null

            parser.parse(decrypted)
        } catch (e: Exception) {
            Log.w(TAG, "Failed to process scan result: ${e.message}")
            null
        }
    }

    companion object {
        private const val TAG = "BleScanner"

        // Xiaomi MiBeacon service UUID
        val MIBEACON_SERVICE_UUID: ParcelUuid = ParcelUuid.fromString("0000fe95-0000-1000-8000-00805f9b34fb")
    }
}

/**
 * Represents a measurement from the S400 scale.
 */
data class S400Measurement(
    val profileId: Int = 0,
    val weightKg: Double? = null,
    val impedanceOhm: Double? = null,
    val impedanceLowOhm: Double? = null,
    val heartRateBpm: Int? = null,
    val deviceTimestamp: Int? = null,
    val receivedAt: Long = System.currentTimeMillis()
) {
    fun isComplete(): Boolean {
        return weightKg != null && (impedanceOhm != null || impedanceLowOhm != null)
    }

    fun merge(other: S400Measurement): S400Measurement {
        return S400Measurement(
            profileId = other.profileId,
            weightKg = other.weightKg ?: weightKg,
            impedanceOhm = other.impedanceOhm ?: impedanceOhm,
            impedanceLowOhm = other.impedanceLowOhm ?: impedanceLowOhm,
            heartRateBpm = other.heartRateBpm ?: heartRateBpm,
            deviceTimestamp = other.deviceTimestamp ?: deviceTimestamp,
            receivedAt = receivedAt
        )
    }
}
