package com.luiggi.cloud.services

import android.content.Context
import com.luiggi.cloud.data.CloudPreferences
import com.luiggi.cloud.data.database.AlertEventEntity
import com.luiggi.cloud.data.database.MonitoringDao
import com.luiggi.cloud.monitoring.AlertRules
import com.luiggi.cloud.monitoring.MetricSnapshot

class AlertProcessor(context: Context, private val dao: MonitoringDao) {
    private val appContext = context.applicationContext
    private val preferences = CloudPreferences(appContext)

    suspend fun evaluate(snapshot: MetricSnapshot) {
        val candidates = AlertRules.evaluate(snapshot, preferences.thresholds()).toMutableList()
        val serviceConfiguration = preferences.serviceConfiguration()
        if (serviceConfiguration.n8nEnabled) {
            val latest = dao.latestServiceCheck("n8n")
            val recentFailures = dao.countRecentOfflineChecks("n8n", System.currentTimeMillis() - N8N_FAILURE_WINDOW_MS)
            if (latest != null && latest.status != ServiceStatus.ONLINE && recentFailures >= REQUIRED_N8N_FAILURES) {
                candidates += com.luiggi.cloud.monitoring.AlertCandidate(
                    "n8n_unavailable",
                    "n8n indisponível",
                    "${recentFailures} verificações recentes não confirmaram o serviço (${latest.address})",
                )
            }
        }

        val activeCodes = candidates.mapTo(mutableSetOf()) { it.code }
        val now = System.currentTimeMillis()
        val currentActive = listOf("memory_high", "storage_high", "battery_temperature_high", "battery_low", "n8n_unavailable")
        currentActive.filterNot(activeCodes::contains).forEach { dao.resolveAlert(it, now) }

        candidates.forEach { candidate ->
            if (dao.findActiveAlert(candidate.code) == null) {
                val alert = AlertEventEntity(
                    code = candidate.code,
                    title = candidate.title,
                    detail = candidate.detail,
                    createdAt = now,
                )
                val id = dao.insertAlert(alert)
                AlertNotifications.postAlert(appContext, id, candidate.title, candidate.detail)
            }
        }
    }

    companion object {
        private const val REQUIRED_N8N_FAILURES = 3
        private const val N8N_FAILURE_WINDOW_MS = 45L * 60L * 1_000L
    }
}
