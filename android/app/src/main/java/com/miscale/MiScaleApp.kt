package com.miscale

import android.app.Application
import androidx.room.Room
import com.miscale.data.AppDatabase
import com.miscale.data.SettingsRepository

class MiScaleApp : Application() {

    lateinit var database: AppDatabase
        private set

    lateinit var settingsRepository: SettingsRepository
        private set

    override fun onCreate() {
        super.onCreate()
        instance = this

        database = Room.databaseBuilder(
            applicationContext,
            AppDatabase::class.java,
            "miscale.db"
        ).build()

        settingsRepository = SettingsRepository(applicationContext)
    }

    companion object {
        lateinit var instance: MiScaleApp
            private set
    }
}
