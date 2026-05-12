package com.miscale.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "settings")

class SettingsRepository(private val context: Context) {

    private object Keys {
        val SCALE_MAC = stringPreferencesKey("scale_mac")
        val BIND_KEY = stringPreferencesKey("bind_key")
        val SERVER_URL = stringPreferencesKey("server_url")
        val API_KEY = stringPreferencesKey("api_key")
        val USER_SEX = stringPreferencesKey("user_sex")
        val USER_AGE = intPreferencesKey("user_age")
        val USER_HEIGHT = intPreferencesKey("user_height")
    }

    val scaleMac: Flow<String?> = context.dataStore.data.map { it[Keys.SCALE_MAC] }
    val bindKey: Flow<String?> = context.dataStore.data.map { it[Keys.BIND_KEY] }
    val serverUrl: Flow<String?> = context.dataStore.data.map { it[Keys.SERVER_URL] }
    val apiKey: Flow<String?> = context.dataStore.data.map { it[Keys.API_KEY] }
    val userSex: Flow<String?> = context.dataStore.data.map { it[Keys.USER_SEX] }
    val userAge: Flow<Int?> = context.dataStore.data.map { it[Keys.USER_AGE] }
    val userHeight: Flow<Int?> = context.dataStore.data.map { it[Keys.USER_HEIGHT] }

    suspend fun getScaleMac(): String? = scaleMac.first()
    suspend fun getBindKey(): String? = bindKey.first()
    suspend fun getServerUrl(): String? = serverUrl.first()
    suspend fun getApiKey(): String? = apiKey.first()
    suspend fun getUserSex(): String? = userSex.first()
    suspend fun getUserAge(): Int? = userAge.first()
    suspend fun getUserHeight(): Int? = userHeight.first()

    suspend fun setScaleConfig(mac: String, bindKey: String) {
        context.dataStore.edit { prefs ->
            prefs[Keys.SCALE_MAC] = mac
            prefs[Keys.BIND_KEY] = bindKey
        }
    }

    suspend fun setServerConfig(url: String, apiKey: String) {
        context.dataStore.edit { prefs ->
            prefs[Keys.SERVER_URL] = url
            prefs[Keys.API_KEY] = apiKey
        }
    }

    suspend fun setUserProfile(sex: String, age: Int, height: Int) {
        context.dataStore.edit { prefs ->
            prefs[Keys.USER_SEX] = sex
            prefs[Keys.USER_AGE] = age
            prefs[Keys.USER_HEIGHT] = height
        }
    }
}
