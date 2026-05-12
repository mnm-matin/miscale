package com.miscale

import android.Manifest
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.miscale.ble.BleScanner
import com.miscale.ble.MiBeaconDecryptor
import com.miscale.ble.S400Measurement
import com.miscale.ble.S400Parser
import com.miscale.data.MeasurementEntity
import com.miscale.data.SyncWorker
import com.miscale.databinding.ActivityMainBinding
import com.miscale.util.BodyComposition
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private var bleScanner: BleScanner? = null
    private var scanJob: Job? = null
    private var isScanning = false
    private var currentMeasurement: S400Measurement? = null

    private val bluetoothAdapter: BluetoothAdapter? by lazy {
        (getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager).adapter
    }

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { permissions ->
        val allGranted = permissions.all { it.value }
        if (allGranted) {
            startScan()
        } else {
            Toast.makeText(this, "Bluetooth permissions required", Toast.LENGTH_SHORT).show()
        }
    }

    private val enableBluetoothLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (bluetoothAdapter?.isEnabled == true) {
            checkPermissionsAndScan()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        setupUI()
        observeMeasurements()
    }

    private fun setupUI() {
        binding.scanButton.setOnClickListener {
            if (isScanning) {
                stopScan()
            } else {
                checkPermissionsAndScan()
            }
        }

        binding.settingsButton.setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }

        updateScanButton()
    }

    private fun observeMeasurements() {
        lifecycleScope.launch {
            MiScaleApp.instance.database.measurementDao().getAllMeasurements().collectLatest { measurements ->
                if (measurements.isNotEmpty()) {
                    displayMeasurement(measurements.first())
                }
            }
        }
    }

    private fun checkPermissionsAndScan() {
        // Check if Bluetooth is enabled
        if (bluetoothAdapter?.isEnabled != true) {
            val enableBtIntent = Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE)
            enableBluetoothLauncher.launch(enableBtIntent)
            return
        }

        // Check permissions
        val requiredPermissions = mutableListOf<String>()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            requiredPermissions.add(Manifest.permission.BLUETOOTH_SCAN)
            requiredPermissions.add(Manifest.permission.BLUETOOTH_CONNECT)
        } else {
            requiredPermissions.add(Manifest.permission.ACCESS_FINE_LOCATION)
        }

        val notGranted = requiredPermissions.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }

        if (notGranted.isNotEmpty()) {
            permissionLauncher.launch(notGranted.toTypedArray())
        } else {
            startScan()
        }
    }

    private fun startScan() {
        lifecycleScope.launch {
            val settings = MiScaleApp.instance.settingsRepository
            val scaleMac = settings.getScaleMac()
            val bindKey = settings.getBindKey()

            if (scaleMac.isNullOrBlank() || bindKey.isNullOrBlank()) {
                Toast.makeText(this@MainActivity, "Please configure scale MAC and bind key in settings", Toast.LENGTH_LONG).show()
                return@launch
            }

            try {
                val decryptor = MiBeaconDecryptor(bindKey, scaleMac)
                val parser = S400Parser()
                bleScanner = BleScanner(this@MainActivity, decryptor, parser)

                isScanning = true
                updateScanButton()
                currentMeasurement = null
                binding.statusText.text = "Scanning for scale..."

                scanJob = lifecycleScope.launch {
                    bleScanner?.startScanning()?.collect { measurement ->
                        handleMeasurement(measurement)
                    }
                }
            } catch (e: Exception) {
                Toast.makeText(this@MainActivity, "Failed to start scan: ${e.message}", Toast.LENGTH_SHORT).show()
                isScanning = false
                updateScanButton()
            }
        }
    }

    private fun stopScan() {
        scanJob?.cancel()
        scanJob = null
        isScanning = false
        updateScanButton()
        binding.statusText.text = if (currentMeasurement?.isComplete() == true) "Measurement complete" else "Scan stopped"
    }

    private fun handleMeasurement(measurement: S400Measurement) {
        val mergedMeasurement = currentMeasurement?.merge(measurement) ?: measurement
        currentMeasurement = mergedMeasurement

        binding.statusText.text = "Receiving data..."
        binding.weightValue.text = mergedMeasurement.weightKg?.let { String.format("%.1f", it) } ?: "--.-"

        if (mergedMeasurement.isComplete()) {
            stopScan()
            saveMeasurement(mergedMeasurement)
        }
    }

    private fun saveMeasurement(measurement: S400Measurement) {
        lifecycleScope.launch {
            val settings = MiScaleApp.instance.settingsRepository
            val sex = settings.getUserSex()
            val age = settings.getUserAge()
            val height = settings.getUserHeight()
            val scaleMac = settings.getScaleMac() ?: ""
            val weightKg = measurement.weightKg ?: return@launch

            // Calculate body composition if profile is configured
            val bodyComp = if (sex != null && age != null && height != null) {
                val impedance = measurement.impedanceOhm ?: measurement.impedanceLowOhm
                if (impedance != null) {
                    try {
                        BodyComposition.compute(
                            weightKg,
                            impedance,
                            BodyComposition.UserProfile(sex, age, height)
                        )
                    } catch (e: Exception) {
                        null
                    }
                } else null
            } else null

            val entity = MeasurementEntity(
                scaleMac = scaleMac,
                profileId = measurement.profileId,
                weightKg = weightKg,
                impedanceOhm = measurement.impedanceOhm,
                impedanceLowOhm = measurement.impedanceLowOhm,
                heartRateBpm = measurement.heartRateBpm,
                deviceTimestamp = measurement.deviceTimestamp,
                bmi = bodyComp?.bmi,
                fatPercent = bodyComp?.fatPercent,
                waterPercent = bodyComp?.waterPercent,
                muscleMassKg = bodyComp?.muscleMassKg,
                boneMassKg = bodyComp?.boneMassKg,
                proteinPercent = bodyComp?.proteinPercent,
                visceralFat = bodyComp?.visceralFat,
                metabolicAgeYears = bodyComp?.metabolicAgeYears,
                bmrKcalDay = bodyComp?.bmrKcalDay,
                idealWeightKg = bodyComp?.idealWeightKg,
                bodyType = bodyComp?.bodyType,
                bodyTypeName = bodyComp?.bodyTypeName,
                userSex = sex,
                userAgeYears = age,
                userHeightCm = height,
                timestamp = System.currentTimeMillis() / 1000
            )

            MiScaleApp.instance.database.measurementDao().insert(entity)
            Toast.makeText(this@MainActivity, "Measurement saved!", Toast.LENGTH_SHORT).show()

            // Trigger sync
            SyncWorker.enqueue(this@MainActivity)
        }
    }

    private fun displayMeasurement(measurement: MeasurementEntity) {
        binding.weightValue.text = String.format("%.1f", measurement.weightKg)
        binding.fatValue.text = measurement.fatPercent?.let { String.format("%.1f%%", it) } ?: "-"
        binding.muscleValue.text = measurement.muscleMassKg?.let { String.format("%.1f kg", it) } ?: "-"
        binding.waterValue.text = measurement.waterPercent?.let { String.format("%.1f%%", it) } ?: "-"
        binding.bmiValue.text = measurement.bmi?.let { String.format("%.1f", it) } ?: "-"
        binding.heartRateValue.text = measurement.heartRateBpm?.toString() ?: "-"

        val dateFormat = SimpleDateFormat("MMM d, HH:mm", Locale.getDefault())
        binding.dateValue.text = dateFormat.format(Date(measurement.timestamp * 1000))

        val syncStatus = if (measurement.isSynced) "Synced" else "Not synced"
        binding.syncStatus.text = syncStatus
    }

    private fun updateScanButton() {
        binding.scanButton.text = if (isScanning) "Stop Scan" else "Start Scan"
    }
}
