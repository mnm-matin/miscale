package com.miscale.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface MeasurementDao {

    @Query("SELECT * FROM measurements ORDER BY timestamp DESC")
    fun getAllMeasurements(): Flow<List<MeasurementEntity>>

    @Query("SELECT * FROM measurements ORDER BY timestamp DESC LIMIT 1")
    suspend fun getLatest(): MeasurementEntity?

    @Query("SELECT * FROM measurements WHERE isSynced = 0")
    suspend fun getUnsyncedMeasurements(): List<MeasurementEntity>

    @Insert
    suspend fun insert(measurement: MeasurementEntity): Long

    @Query("UPDATE measurements SET isSynced = 1, serverMeasurementId = :serverId WHERE id = :id")
    suspend fun markSynced(id: Long, serverId: Int)

    @Query("DELETE FROM measurements WHERE id = :id")
    suspend fun delete(id: Long)
}
