package com.luiggi.cloud.data

import android.content.Context

data class AlertThresholds(
    val memoryPercent: Int = 85,
    val storagePercent: Int = 90,
    val batteryPercent: Int = 20,
    val batteryTemperatureC: Float = 45f,
)

data class ServiceConfiguration(
    val n8nEnabled: Boolean = true,
    val n8nHost: String = "localhost",
    val n8nPort: Int = 5680,
    val n8nPath: String = "/healthz",
    val n8nHttps: Boolean = false,
    val sshEnabled: Boolean = true,
    val sshHost: String = "localhost",
    val sshPort: Int = 8022,
)

class CloudPreferences(context: Context) {
    private val values = context.applicationContext.getSharedPreferences("cloud_preferences", Context.MODE_PRIVATE)

    var monitoringEnabled: Boolean
        get() = values.getBoolean(KEY_MONITORING, false)
        set(value) { values.edit().putBoolean(KEY_MONITORING, value).apply() }

    var sampleIntervalSeconds: Int
        get() = values.getInt(KEY_SAMPLE_INTERVAL, 60).coerceIn(30, 300)
        set(value) { values.edit().putInt(KEY_SAMPLE_INTERVAL, value.coerceIn(30, 300)).apply() }

    var historyRetentionDays: Int
        get() = values.getInt(KEY_RETENTION, 30).coerceIn(1, 90)
        set(value) { values.edit().putInt(KEY_RETENTION, value.coerceIn(1, 90)).apply() }

    fun thresholds() = AlertThresholds(
        memoryPercent = values.getInt(KEY_MEMORY, 85),
        storagePercent = values.getInt(KEY_STORAGE, 90),
        batteryPercent = values.getInt(KEY_BATTERY, 20),
        batteryTemperatureC = values.getFloat(KEY_TEMPERATURE, 45f),
    )

    fun saveThresholds(thresholds: AlertThresholds) {
        values.edit()
            .putInt(KEY_MEMORY, thresholds.memoryPercent.coerceIn(50, 98))
            .putInt(KEY_STORAGE, thresholds.storagePercent.coerceIn(50, 99))
            .putInt(KEY_BATTERY, thresholds.batteryPercent.coerceIn(5, 50))
            .putFloat(KEY_TEMPERATURE, thresholds.batteryTemperatureC.coerceIn(30f, 60f))
            .apply()
    }

    fun serviceConfiguration() = ServiceConfiguration(
        n8nEnabled = values.getBoolean(KEY_N8N_ENABLED, true),
        n8nHost = values.getString(KEY_N8N_HOST, "localhost") ?: "localhost",
        n8nPort = values.getInt(KEY_N8N_PORT, 5680).coerceIn(1, 65535),
        n8nPath = values.getString(KEY_N8N_PATH, "/healthz") ?: "/healthz",
        n8nHttps = values.getBoolean(KEY_N8N_HTTPS, false),
        sshEnabled = values.getBoolean(KEY_SSH_ENABLED, true),
        sshHost = values.getString(KEY_SSH_HOST, "localhost") ?: "localhost",
        sshPort = values.getInt(KEY_SSH_PORT, 8022).coerceIn(1, 65535),
    )

    fun saveServiceConfiguration(configuration: ServiceConfiguration) {
        val safePath = configuration.n8nPath.trim().let { if (it.startsWith('/')) it else "/$it" }
            .take(120)
        values.edit()
            .putBoolean(KEY_N8N_ENABLED, configuration.n8nEnabled)
            .putString(KEY_N8N_HOST, configuration.n8nHost.trim().take(253))
            .putInt(KEY_N8N_PORT, configuration.n8nPort.coerceIn(1, 65535))
            .putString(KEY_N8N_PATH, safePath)
            .putBoolean(KEY_N8N_HTTPS, configuration.n8nHttps)
            .putBoolean(KEY_SSH_ENABLED, configuration.sshEnabled)
            .putString(KEY_SSH_HOST, configuration.sshHost.trim().take(253))
            .putInt(KEY_SSH_PORT, configuration.sshPort.coerceIn(1, 65535))
            .apply()
    }

    companion object {
        private const val KEY_MONITORING = "monitoring_enabled"
        private const val KEY_SAMPLE_INTERVAL = "sample_interval_seconds"
        private const val KEY_RETENTION = "history_retention_days"
        private const val KEY_MEMORY = "threshold_memory"
        private const val KEY_STORAGE = "threshold_storage"
        private const val KEY_BATTERY = "threshold_battery"
        private const val KEY_TEMPERATURE = "threshold_temperature"
        private const val KEY_N8N_ENABLED = "n8n_enabled"
        private const val KEY_N8N_HOST = "n8n_host"
        private const val KEY_N8N_PORT = "n8n_port"
        private const val KEY_N8N_PATH = "n8n_path"
        private const val KEY_N8N_HTTPS = "n8n_https"
        private const val KEY_SSH_ENABLED = "ssh_enabled"
        private const val KEY_SSH_HOST = "ssh_host"
        private const val KEY_SSH_PORT = "ssh_port"
    }
}
