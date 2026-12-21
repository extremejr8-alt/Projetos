package com.luiggi.cloud.data.database

import androidx.room.Entity
import androidx.room.ColumnInfo
import androidx.room.Index
import androidx.room.PrimaryKey
import com.luiggi.cloud.monitoring.MetricSnapshot

@Entity(tableName = "metric_snapshots", indices = [Index("sourceDeviceId", "capturedAt")])
data class MetricSnapshotEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    @ColumnInfo(defaultValue = "'client'") val sourceDeviceId: String = "client",
    val deviceName: String? = null,
    val agentVersion: String? = null,
    @ColumnInfo(defaultValue = "1") val uptimeAvailable: Boolean = true,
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
    fun toMetricSnapshot() = MetricSnapshot(
        capturedAt = capturedAt,
        uptimeSeconds = uptimeSeconds,
        memoryTotalBytes = memoryTotalBytes,
        memoryAvailableBytes = memoryAvailableBytes,
        swapTotalBytes = swapTotalBytes,
        swapFreeBytes = swapFreeBytes,
        storageTotalBytes = storageTotalBytes,
        storageAvailableBytes = storageAvailableBytes,
        cpuUsagePercent = cpuUsagePercent,
        cpuFrequencyKhz = cpuFrequencyKhz,
        systemLoad1m = systemLoad1m,
        cpuTemperatureC = cpuTemperatureC,
        batteryPercent = batteryPercent,
        batteryTemperatureC = batteryTemperatureC,
        batteryVoltageMv = batteryVoltageMv,
        batteryHealth = batteryHealth,
        isCharging = isCharging,
        networkType = networkType,
        localIpAddress = localIpAddress,
        internetValidated = internetValidated,
        wifiSignalDbm = wifiSignalDbm,
        networkRxBytesSinceBoot = networkRxBytesSinceBoot,
        networkTxBytesSinceBoot = networkTxBytesSinceBoot,
    )

    companion object {
        fun from(snapshot: MetricSnapshot) = MetricSnapshotEntity(
            capturedAt = snapshot.capturedAt,
            uptimeSeconds = snapshot.uptimeSeconds,
            memoryTotalBytes = snapshot.memoryTotalBytes,
            memoryAvailableBytes = snapshot.memoryAvailableBytes,
            swapTotalBytes = snapshot.swapTotalBytes,
            swapFreeBytes = snapshot.swapFreeBytes,
            storageTotalBytes = snapshot.storageTotalBytes,
            storageAvailableBytes = snapshot.storageAvailableBytes,
            cpuUsagePercent = snapshot.cpuUsagePercent,
            cpuFrequencyKhz = snapshot.cpuFrequencyKhz,
            systemLoad1m = snapshot.systemLoad1m,
            cpuTemperatureC = snapshot.cpuTemperatureC,
            batteryPercent = snapshot.batteryPercent,
            batteryTemperatureC = snapshot.batteryTemperatureC,
            batteryVoltageMv = snapshot.batteryVoltageMv,
            batteryHealth = snapshot.batteryHealth,
            isCharging = snapshot.isCharging,
            networkType = snapshot.networkType,
            localIpAddress = snapshot.localIpAddress,
            internetValidated = snapshot.internetValidated,
            wifiSignalDbm = snapshot.wifiSignalDbm,
            networkRxBytesSinceBoot = snapshot.networkRxBytesSinceBoot,
            networkTxBytesSinceBoot = snapshot.networkTxBytesSinceBoot,
        )
    }
}

@Entity(tableName = "service_checks", indices = [Index("serviceKey", "checkedAt"), Index("sourceDeviceId", "serviceKey", "checkedAt")])
data class ServiceCheckEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val serviceKey: String,
    val displayName: String,
    val address: String,
    val status: String,
    val responseMillis: Long?,
    val checkedAt: Long,
    val detail: String?,
    @ColumnInfo(defaultValue = "'client'") val sourceDeviceId: String = "client",
)

@Entity(tableName = "alert_events", indices = [Index("code", "isActive")])
data class AlertEventEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val code: String,
    val title: String,
    val detail: String,
    val createdAt: Long,
    val resolvedAt: Long? = null,
    val isActive: Boolean = true,
)
