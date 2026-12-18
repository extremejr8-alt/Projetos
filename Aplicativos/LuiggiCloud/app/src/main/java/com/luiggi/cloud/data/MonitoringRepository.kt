package com.luiggi.cloud.data

import android.content.Context
import com.luiggi.cloud.data.database.AppDatabase
import com.luiggi.cloud.data.database.MetricSnapshotEntity
import com.luiggi.cloud.monitoring.AndroidMetricsCollector
import com.luiggi.cloud.services.AlertProcessor
import com.luiggi.cloud.services.ServiceProbe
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

    fun latestServiceCheck(key: String) = dao.observeLatestServiceCheck(key)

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
        private const val MILLIS_PER_DAY = 24L * 60L * 60L * 1_000L
    }
}
