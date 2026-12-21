package com.luiggi.cloud.data

import android.content.Context
import com.luiggi.cloud.data.database.AppDatabase
import com.luiggi.cloud.data.database.MetricSnapshotEntity
import com.luiggi.cloud.monitoring.AndroidMetricsCollector
import com.luiggi.cloud.services.AlertProcessor
import com.luiggi.cloud.services.ServiceProbe
import com.luiggi.cloud.services.J4AgentClient
import com.luiggi.cloud.services.toSnapshotEntity
import com.luiggi.cloud.services.catalogDetail
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class MonitoringRepository(context: Context) {
    private val appContext = context.applicationContext
    private val dao = AppDatabase.get(appContext).monitoringDao()
    private val collector = AndroidMetricsCollector(appContext)
    private val serviceProbe = ServiceProbe(appContext)
    private val preferences = CloudPreferences(appContext)
    private val alerts = AlertProcessor(appContext, dao)

    val latestSnapshot = dao.observeLatestSnapshot()
    val activeAlerts = dao.observeActiveAlerts()
    val recentAlerts = dao.observeRecentAlerts(100)

    fun historySince(since: Long) = dao.observeSnapshotsSince(since)

    fun latestForDevice(deviceId: String) = dao.observeLatestSnapshot(deviceId)

    fun historyForDevice(deviceId: String, since: Long) = dao.observeSnapshotsSince(since, deviceId)

    suspend fun saveRemoteSnapshot(snapshot: MetricSnapshotEntity) = withContext(Dispatchers.IO) {
        dao.insertSnapshot(snapshot)
    }

    fun latestServiceCheck(key: String, sourceDeviceId: String = "client") = dao.observeLatestServiceCheck(key, sourceDeviceId)

    fun serviceCatalog(sourceDeviceId: String) = dao.observeServiceCatalog(sourceDeviceId)

    suspend fun saveRemoteServiceCheck(check: com.luiggi.cloud.data.database.ServiceCheckEntity) = withContext(Dispatchers.IO) {
        dao.insertServiceCheck(check)
    }

    suspend fun pollRemoteAndStore(): com.luiggi.cloud.services.J4Metrics? = withContext(Dispatchers.IO) {
        val host = preferences.j4Host
        val key = preferences.j4Key
        if (host.isBlank() || key.isBlank()) return@withContext null
        if (!remotePollMutex.tryLock()) return@withContext null
        try {
        val response = J4AgentClient.fetch(host, preferences.j4Port, key, preferences.j4TimeoutMillis)
        val trustedId = preferences.trustedDeviceId
        check(trustedId.isBlank() || trustedId == response.deviceId) { "IDENTITY_MISMATCH" }
        if (trustedId.isBlank()) preferences.trustedDeviceId = response.deviceId
        dao.insertSnapshot(response.toSnapshotEntity())
        response.services.forEach { item ->
            val serviceKey = item.optString("key")
            dao.insertServiceCheck(com.luiggi.cloud.data.database.ServiceCheckEntity(
                serviceKey=serviceKey, displayName=item.optString("name", serviceKey), address=item.optString("address"),
                status=item.optString("status", "UNKNOWN"), responseMillis=if (item.has("responseMillis") && !item.isNull("responseMillis")) item.optLong("responseMillis") else null,
                checkedAt=item.optLong("checkedAt", response.collectedAt), detail=item.catalogDetail(), sourceDeviceId=response.deviceId,
            ))
        }
        pruneOldData()
        response
        } finally { remotePollMutex.unlock() }
    }

    suspend fun sampleAndStore() = withContext(Dispatchers.IO) {
        val snapshot = collector.collect()
        dao.insertSnapshot(MetricSnapshotEntity.from(snapshot))
        val checks = serviceProbe.checkAll(preferences.serviceConfiguration())
        checks.forEach { dao.insertServiceCheck(it) }
        alerts.evaluate(snapshot)
        pruneOldData()
        snapshot
    }

    suspend fun checkServices() = withContext(Dispatchers.IO) {
        val checks = serviceProbe.checkAll(preferences.serviceConfiguration())
        checks.forEach { dao.insertServiceCheck(it) }
        val latest = dao.snapshotsSince(0, 1).firstOrNull()
        latest?.let { alerts.evaluate(it.toMetricSnapshot()) }
        checks
    }

    suspend fun sampleForDisplay() = withContext(Dispatchers.IO) { collector.collect() }

    private suspend fun pruneOldData() {
        val cutoff = System.currentTimeMillis() - preferences.historyRetentionDays * MILLIS_PER_DAY
        dao.deleteOldSnapshots(cutoff)
        dao.deleteOldServiceChecks(cutoff)
        dao.deleteOldResolvedAlerts(cutoff)
    }

    companion object {
        private val remotePollMutex = Mutex()
        private const val MILLIS_PER_DAY = 24L * 60L * 60L * 1_000L
    }
}
