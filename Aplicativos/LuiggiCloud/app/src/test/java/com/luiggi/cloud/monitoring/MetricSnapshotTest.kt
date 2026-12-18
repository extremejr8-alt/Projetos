package com.luiggi.cloud.monitoring

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MetricSnapshotTest {
    @Test fun calculatesAvailablePercentagesFromCollectedByteCounts() {
        val snapshot = MetricSnapshot(
            capturedAt = 1L, uptimeSeconds = 0L,
            memoryTotalBytes = 1000L, memoryAvailableBytes = 250L,
            swapTotalBytes = 100L, swapFreeBytes = 40L,
            storageTotalBytes = 500L, storageAvailableBytes = 125L,
            cpuUsagePercent = null, cpuFrequencyKhz = null, systemLoad1m = null, cpuTemperatureC = null,
            batteryPercent = null, batteryTemperatureC = null, batteryVoltageMv = null, batteryHealth = null,
            isCharging = null, networkType = null, localIpAddress = null, internetValidated = null,
            wifiSignalDbm = null, networkRxBytesSinceBoot = null, networkTxBytesSinceBoot = null,
        )
        assertEquals(75f, snapshot.memoryUsagePercent!!, 0.01f)
        assertEquals(75f, snapshot.storageUsagePercent!!, 0.01f)
        assertEquals(60f, snapshot.swapUsagePercent!!, 0.01f)
    }

    @Test fun leavesMetricsUnavailableWhenAndroidDoesNotExposeThem() {
        val snapshot = MetricSnapshot(
            capturedAt = 1L, uptimeSeconds = 0L,
            memoryTotalBytes = null, memoryAvailableBytes = null,
            swapTotalBytes = null, swapFreeBytes = null,
            storageTotalBytes = 0L, storageAvailableBytes = 0L,
            cpuUsagePercent = null, cpuFrequencyKhz = null, systemLoad1m = null, cpuTemperatureC = null,
            batteryPercent = null, batteryTemperatureC = null, batteryVoltageMv = null, batteryHealth = null,
            isCharging = null, networkType = null, localIpAddress = null, internetValidated = null,
            wifiSignalDbm = null, networkRxBytesSinceBoot = null, networkTxBytesSinceBoot = null,
        )
        assertNull(snapshot.memoryUsagePercent)
        assertNull(snapshot.storageUsagePercent)
        assertNull(snapshot.swapUsagePercent)
    }
}
