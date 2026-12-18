package com.luiggi.cloud.monitoring

/** A real device sample. Null values mean that Android did not expose that metric. */
data class MetricSnapshot(
    val capturedAt: Long,
    val uptimeSeconds: Long,
    val memoryTotalBytes: Long?,
    val memoryAvailableBytes: Long?,
    val swapTotalBytes: Long?,
    val swapFreeBytes: Long?,
    val storageTotalBytes: Long?,
    val storageAvailableBytes: Long?,
    val cpuUsagePercent: Float?,
    val cpuFrequencyKhz: Long?,
    val systemLoad1m: Float?,
    val cpuTemperatureC: Float?,
    val batteryPercent: Int?,
    val batteryTemperatureC: Float?,
    val batteryVoltageMv: Int?,
    val batteryHealth: String?,
    val isCharging: Boolean?,
    val networkType: String?,
    val localIpAddress: String?,
    val internetValidated: Boolean?,
    val wifiSignalDbm: Int?,
    val networkRxBytesSinceBoot: Long?,
    val networkTxBytesSinceBoot: Long?,
) {
    val memoryUsedBytes: Long?
        get() = if (memoryTotalBytes != null && memoryAvailableBytes != null) {
            (memoryTotalBytes - memoryAvailableBytes).coerceAtLeast(0)
        } else null

    val memoryUsagePercent: Float?
        get() = percentage(memoryUsedBytes, memoryTotalBytes)

    val storageUsedBytes: Long?
        get() = if (storageTotalBytes != null && storageAvailableBytes != null) {
            (storageTotalBytes - storageAvailableBytes).coerceAtLeast(0)
        } else null

    val storageUsagePercent: Float?
        get() = percentage(storageUsedBytes, storageTotalBytes)

    val swapUsagePercent: Float?
        get() = if (swapTotalBytes != null && swapFreeBytes != null) {
            percentage((swapTotalBytes - swapFreeBytes).coerceAtLeast(0), swapTotalBytes)
        } else null

    companion object {
        private fun percentage(used: Long?, total: Long?): Float? {
            if (used == null || total == null || total <= 0L) return null
            return (used.toDouble() * 100.0 / total).toFloat().coerceIn(0f, 100f)
        }
    }
}
