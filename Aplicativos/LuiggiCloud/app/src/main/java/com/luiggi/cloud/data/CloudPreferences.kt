package com.luiggi.cloud.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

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

data class DashboardLayout(
    val metricOrder: List<String> = METRICS,
    val visibleMetrics: Set<String> = METRICS.toSet(),
    val serviceOrder: List<String> = SERVICES,
    val visibleServices: Set<String> = SERVICES.toSet(),
    val sectionOrder: List<String> = SECTIONS,
    val visibleSections: Set<String> = SECTIONS.toSet(),
) {
    companion object {
        val METRICS = listOf("ram", "storage", "cpu", "temperature", "battery", "wifi", "ip", "uptime")
        val SERVICES = listOf("n8n", "ssh", "termux-agent")
        val SECTIONS = listOf("general", "metrics", "services", "history", "connectivity", "device")
    }
}

class CloudPreferences(context: Context) {
    private val values = context.applicationContext.getSharedPreferences("cloud_preferences", Context.MODE_PRIVATE)

    var j4Host: String
        get() = values.getString("j4_host", "") ?: ""
        set(value) { values.edit().putString("j4_host", value.trim().take(253)).apply() }
    var j4Port: Int
        get() = values.getInt("j4_port", 8787).coerceIn(1, 65535)
        set(value) { values.edit().putInt("j4_port", value.coerceIn(1, 65535)).apply() }
    var j4Key: String
        get() = values.getString("j4_key", null)?.let { runCatching { decrypt(it) }.getOrNull() } ?: ""
        set(value) { values.edit().putString("j4_key", if (value.isBlank()) "" else encrypt(value.trim())).apply() }
    var j4TimeoutMillis: Int
        get() = values.getInt("j4_timeout", 5000).coerceIn(1000, 15000)
        set(value) { values.edit().putInt("j4_timeout", value.coerceIn(1000, 15000)).apply() }
    var trustedDeviceId: String
        get() = values.getString("j4_device_id", "") ?: ""
        set(value) { values.edit().putString("j4_device_id", value.take(80)).apply() }

    fun dashboardLayout(): DashboardLayout {
        fun order(key: String, defaults: List<String>): List<String> {
            val saved = values.getString(key, null)?.split(',')?.filter { it in defaults }.orEmpty()
            return (saved + defaults).distinct()
        }
        fun visible(key: String, defaults: List<String>): Set<String> = values.getString(key, null)?.split(',')?.filter { it in defaults }?.toSet() ?: defaults.toSet()
        return DashboardLayout(
            metricOrder = order("dashboard_metric_order", DashboardLayout.METRICS),
            visibleMetrics = visible("dashboard_metric_visible", DashboardLayout.METRICS),
            serviceOrder = order("dashboard_service_order", DashboardLayout.SERVICES),
            visibleServices = visible("dashboard_service_visible", DashboardLayout.SERVICES),
            sectionOrder = order("dashboard_section_order", DashboardLayout.SECTIONS),
            visibleSections = visible("dashboard_section_visible", DashboardLayout.SECTIONS),
        )
    }

    fun saveDashboardLayout(layout: DashboardLayout) {
        val metrics = layout.metricOrder.filter { it in DashboardLayout.METRICS }.distinct() + DashboardLayout.METRICS.filterNot { it in layout.metricOrder }
        val sections = layout.sectionOrder.filter { it in DashboardLayout.SECTIONS }.distinct() + DashboardLayout.SECTIONS.filterNot { it in layout.sectionOrder }
        val services = layout.serviceOrder.filter { it in DashboardLayout.SERVICES }.distinct() + DashboardLayout.SERVICES.filterNot { it in layout.serviceOrder }
        values.edit()
            .putString("dashboard_metric_order", metrics.joinToString(","))
            .putString("dashboard_metric_visible", layout.visibleMetrics.intersect(DashboardLayout.METRICS.toSet()).joinToString(","))
            .putString("dashboard_service_order", services.joinToString(","))
            .putString("dashboard_service_visible", layout.visibleServices.intersect(DashboardLayout.SERVICES.toSet()).joinToString(","))
            .putString("dashboard_section_order", sections.joinToString(","))
            .putString("dashboard_section_visible", layout.visibleSections.intersect(DashboardLayout.SECTIONS.toSet()).joinToString(","))
            .apply()
    }

    private fun secretKey(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey("luiggi_cloud_j4_secret", null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder("luiggi_cloud_j4_secret", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return generator.generateKey()
    }
    private fun encrypt(value: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, secretKey()) }
        return Base64.encodeToString(cipher.iv + cipher.doFinal(value.toByteArray()), Base64.NO_WRAP)
    }
    private fun decrypt(value: String): String {
        val bytes = Base64.decode(value, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, secretKey(), GCMParameterSpec(128, bytes.copyOfRange(0, 12))) }
        return String(cipher.doFinal(bytes.copyOfRange(12, bytes.size)))
    }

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
