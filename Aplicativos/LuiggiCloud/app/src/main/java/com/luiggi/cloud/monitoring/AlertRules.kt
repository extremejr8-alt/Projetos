package com.luiggi.cloud.monitoring

import com.luiggi.cloud.data.AlertThresholds
import com.luiggi.cloud.data.database.MetricSnapshotEntity

data class AlertCandidate(val code: String, val title: String, val detail: String)

object AlertRules {
    fun evaluate(snapshot: MetricSnapshot, thresholds: AlertThresholds): List<AlertCandidate> = buildList {
        snapshot.memoryUsagePercent?.let { percent ->
            if (percent >= thresholds.memoryPercent) {
                add(AlertCandidate("memory_high", "RAM elevada", "Uso de memória em ${percent.toInt()}%"))
            }
        }
        snapshot.storageUsagePercent?.let { percent ->
            if (percent >= thresholds.storagePercent) {
                add(AlertCandidate("storage_high", "Pouco armazenamento", "Armazenamento utilizado em ${percent.toInt()}%"))
            }
        }
        snapshot.batteryTemperatureC?.let { temperature ->
            if (temperature >= thresholds.batteryTemperatureC) {
                add(AlertCandidate("battery_temperature_high", "Temperatura elevada", "Bateria a ${"%.1f".format(temperature)} °C"))
            }
        }
        snapshot.batteryPercent?.let { percent ->
            if (percent <= thresholds.batteryPercent && snapshot.isCharging != true) {
                add(AlertCandidate("battery_low", "Bateria baixa", "Bateria em $percent%"))
            }
        }
    }

    fun evaluateN8n(snapshot: MetricSnapshotEntity, thresholds: AlertThresholds) = AlertRules.evaluate(
        snapshot.toMetricSnapshot(),
        thresholds,
    )
}
