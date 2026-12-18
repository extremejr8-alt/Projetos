package com.luiggi.cloud.data.database

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface MonitoringDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertSnapshot(snapshot: MetricSnapshotEntity): Long

    @Query("SELECT * FROM metric_snapshots ORDER BY capturedAt DESC LIMIT 1")
    fun observeLatestSnapshot(): Flow<MetricSnapshotEntity?>

    @Query("SELECT * FROM metric_snapshots WHERE capturedAt >= :since ORDER BY capturedAt ASC")
    fun observeSnapshotsSince(since: Long): Flow<List<MetricSnapshotEntity>>

    @Query("SELECT * FROM metric_snapshots WHERE capturedAt >= :since ORDER BY capturedAt DESC LIMIT :limit")
    suspend fun snapshotsSince(since: Long, limit: Int): List<MetricSnapshotEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertServiceCheck(check: ServiceCheckEntity): Long

    @Query("SELECT * FROM service_checks WHERE serviceKey = :key ORDER BY checkedAt DESC LIMIT 1")
    fun observeLatestServiceCheck(key: String): Flow<ServiceCheckEntity?>

    @Query("SELECT * FROM service_checks WHERE serviceKey = :key ORDER BY checkedAt DESC LIMIT 1")
    suspend fun latestServiceCheck(key: String): ServiceCheckEntity?

    @Query("SELECT COUNT(*) FROM service_checks WHERE serviceKey = :key AND status IN ('OFFLINE', 'DEGRADED') AND checkedAt >= :since")
    suspend fun countRecentOfflineChecks(key: String, since: Long): Int

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAlert(alert: AlertEventEntity): Long

    @Query("SELECT * FROM alert_events WHERE isActive = 1 ORDER BY createdAt DESC")
    fun observeActiveAlerts(): Flow<List<AlertEventEntity>>

    @Query("SELECT * FROM alert_events ORDER BY createdAt DESC LIMIT :limit")
    fun observeRecentAlerts(limit: Int): Flow<List<AlertEventEntity>>

    @Query("SELECT * FROM alert_events WHERE code = :code AND isActive = 1 LIMIT 1")
    suspend fun findActiveAlert(code: String): AlertEventEntity?

    @Query("UPDATE alert_events SET isActive = 0, resolvedAt = :resolvedAt WHERE code = :code AND isActive = 1")
    suspend fun resolveAlert(code: String, resolvedAt: Long)

    @Query("UPDATE alert_events SET isActive = 0, resolvedAt = :resolvedAt WHERE id = :id")
    suspend fun dismissAlert(id: Long, resolvedAt: Long)

    @Query("DELETE FROM metric_snapshots WHERE capturedAt < :cutoff")
    suspend fun deleteOldSnapshots(cutoff: Long)

    @Query("DELETE FROM service_checks WHERE checkedAt < :cutoff")
    suspend fun deleteOldServiceChecks(cutoff: Long)

    @Query("DELETE FROM alert_events WHERE isActive = 0 AND resolvedAt < :cutoff")
    suspend fun deleteOldResolvedAlerts(cutoff: Long)
}
