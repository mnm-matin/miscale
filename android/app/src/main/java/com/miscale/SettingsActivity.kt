package com.miscale

import android.os.Bundle
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.miscale.databinding.ActivitySettingsBinding
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class SettingsActivity : AppCompatActivity() {

    private lateinit var binding: ActivitySettingsBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivitySettingsBinding.inflate(layoutInflater)
        setContentView(binding.root)

        setupUI()
        loadSettings()
    }

    private fun setupUI() {
        binding.backButton.setOnClickListener {
            finish()
        }

        binding.saveButton.setOnClickListener {
            saveSettings()
        }
    }

    private fun loadSettings() {
        lifecycleScope.launch {
            val settings = MiScaleApp.instance.settingsRepository

            binding.scaleMacInput.setText(settings.scaleMac.first() ?: "")
            binding.bindKeyInput.setText(settings.bindKey.first() ?: "")
            binding.serverUrlInput.setText(settings.serverUrl.first() ?: "")
            binding.apiKeyInput.setText(settings.apiKey.first() ?: "")

            val sex = settings.userSex.first()
            when (sex?.lowercase()) {
                "male" -> binding.sexMale.isChecked = true
                "female" -> binding.sexFemale.isChecked = true
            }

            settings.userAge.first()?.let { binding.ageInput.setText(it.toString()) }
            settings.userHeight.first()?.let { binding.heightInput.setText(it.toString()) }
        }
    }

    private fun saveSettings() {
        lifecycleScope.launch {
            val settings = MiScaleApp.instance.settingsRepository

            // Scale config
            val scaleMac = binding.scaleMacInput.text.toString().trim().uppercase()
            val bindKey = binding.bindKeyInput.text.toString().trim().lowercase()

            if (scaleMac.isNotEmpty() && bindKey.isNotEmpty()) {
                // Validate MAC format
                if (!scaleMac.matches(Regex("^([0-9A-F]{2}:){5}[0-9A-F]{2}$"))) {
                    Toast.makeText(this@SettingsActivity, "Invalid MAC address format (use XX:XX:XX:XX:XX:XX)", Toast.LENGTH_SHORT).show()
                    return@launch
                }
                // Validate bind key (32 hex chars)
                if (!bindKey.matches(Regex("^[0-9a-f]{32}$"))) {
                    Toast.makeText(this@SettingsActivity, "Invalid bind key (must be 32 hex characters)", Toast.LENGTH_SHORT).show()
                    return@launch
                }
                settings.setScaleConfig(scaleMac, bindKey)
            }

            // Server config
            val serverUrl = binding.serverUrlInput.text.toString().trim()
            val apiKey = binding.apiKeyInput.text.toString().trim()
            if (serverUrl.isNotEmpty() && apiKey.isNotEmpty()) {
                settings.setServerConfig(serverUrl, apiKey)
            }

            // User profile
            val sex = if (binding.sexMale.isChecked) "male" else if (binding.sexFemale.isChecked) "female" else null
            val ageStr = binding.ageInput.text.toString().trim()
            val heightStr = binding.heightInput.text.toString().trim()

            if (sex != null && ageStr.isNotEmpty() && heightStr.isNotEmpty()) {
                val age = ageStr.toIntOrNull()
                val height = heightStr.toIntOrNull()
                if (age != null && height != null && age in 10..120 && height in 50..250) {
                    settings.setUserProfile(sex, age, height)
                } else {
                    Toast.makeText(this@SettingsActivity, "Invalid age or height", Toast.LENGTH_SHORT).show()
                    return@launch
                }
            }

            Toast.makeText(this@SettingsActivity, "Settings saved", Toast.LENGTH_SHORT).show()
            finish()
        }
    }
}
