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

    @Query("SELECT * FROM metric_snapshots WHERE sourceDeviceId = :sourceDeviceId ORDER BY capturedAt DESC LIMIT 1")
    fun observeLatestSnapshot(sourceDeviceId: String = "client"): Flow<MetricSnapshotEntity?>

    @Query("SELECT * FROM metric_snapshots WHERE sourceDeviceId = :sourceDeviceId AND capturedAt >= :since ORDER BY capturedAt ASC")
    fun observeSnapshotsSince(since: Long, sourceDeviceId: String = "client"): Flow<List<MetricSnapshotEntity>>

    @Query("SELECT * FROM metric_snapshots WHERE sourceDeviceId = :sourceDeviceId AND capturedAt >= :since ORDER BY capturedAt DESC LIMIT :limit")
    suspend fun snapshotsSince(since: Long, limit: Int, sourceDeviceId: String = "client"): List<MetricSnapshotEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertServiceCheck(check: ServiceCheckEntity): Long

    @Query("SELECT * FROM service_checks WHERE serviceKey = :key AND sourceDeviceId = :sourceDeviceId ORDER BY checkedAt DESC LIMIT 1")
    fun observeLatestServiceCheck(key: String, sourceDeviceId: String = "client"): Flow<ServiceCheckEntity?>

    @Query("SELECT * FROM service_checks WHERE sourceDeviceId = :sourceDeviceId ORDER BY checkedAt DESC LIMIT 500")
    fun observeServiceCatalog(sourceDeviceId: String): Flow<List<ServiceCheckEntity>>

    @Query("SELECT * FROM service_checks WHERE serviceKey = :key AND sourceDeviceId = :sourceDeviceId ORDER BY checkedAt DESC LIMIT 1")
    suspend fun latestServiceCheck(key: String, sourceDeviceId: String = "client"): ServiceCheckEntity?

    @Query("SELECT COUNT(*) FROM service_checks WHERE serviceKey = :key AND sourceDeviceId = :sourceDeviceId AND status IN ('OFFLINE', 'DEGRADED') AND checkedAt >= :since")
    suspend fun countRecentOfflineChecks(key: String, since: Long, sourceDeviceId: String = "client"): Int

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
