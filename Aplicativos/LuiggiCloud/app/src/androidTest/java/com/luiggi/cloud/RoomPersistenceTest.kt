package com.luiggi.cloud

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.luiggi.cloud.data.database.AppDatabase
import com.luiggi.cloud.data.database.MetricSnapshotEntity
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class RoomPersistenceTest {
    @Test fun querySeparatesClientHistoryFromMonitoredHost() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val database = Room.inMemoryDatabaseBuilder(context, AppDatabase::class.java).allowMainThreadQueries().build()
        try {
            val dao = database.monitoringDao()
            kotlinx.coroutines.runBlocking {
                dao.insertSnapshot(MetricSnapshotEntity(capturedAt=10, uptimeSeconds=1, memoryTotalBytes=10, memoryAvailableBytes=5, swapTotalBytes=null, swapFreeBytes=null, storageTotalBytes=null, storageAvailableBytes=null, cpuUsagePercent=null, cpuFrequencyKhz=null, systemLoad1m=null, cpuTemperatureC=null, batteryPercent=null, batteryTemperatureC=null, batteryVoltageMv=null, batteryHealth=null, isCharging=null, networkType=null, localIpAddress=null, internetValidated=null, wifiSignalDbm=null, networkRxBytesSinceBoot=null, networkTxBytesSinceBoot=null))
                dao.insertSnapshot(MetricSnapshotEntity(sourceDeviceId="j4-test", deviceName="Galaxy J4", capturedAt=20, uptimeSeconds=2, memoryTotalBytes=20, memoryAvailableBytes=5, swapTotalBytes=null, swapFreeBytes=null, storageTotalBytes=null, storageAvailableBytes=null, cpuUsagePercent=null, cpuFrequencyKhz=null, systemLoad1m=null, cpuTemperatureC=null, batteryPercent=null, batteryTemperatureC=null, batteryVoltageMv=null, batteryHealth=null, isCharging=null, networkType=null, localIpAddress=null, internetValidated=null, wifiSignalDbm=null, networkRxBytesSinceBoot=null, networkTxBytesSinceBoot=null))
                assertEquals("client", dao.snapshotsSince(0, 10).single().sourceDeviceId)
                assertEquals("j4-test", dao.snapshotsSince(0, 10, "j4-test").single().sourceDeviceId)
            }
        } finally { database.close() }
    }

    @Test fun storedHistorySurvivesClosingAndReopeningDatabase() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val name = "luiggi_cloud_persistence_test.db"
        context.deleteDatabase(name)
        val original = Room.databaseBuilder(context, AppDatabase::class.java, name).build()
        val row = MetricSnapshotEntity(
            capturedAt = 1_700_000_000_000L, uptimeSeconds = 3600L,
            memoryTotalBytes = 1_000L, memoryAvailableBytes = 400L,
            swapTotalBytes = null, swapFreeBytes = null,
            storageTotalBytes = 2_000L, storageAvailableBytes = 500L,
            cpuUsagePercent = null, cpuFrequencyKhz = null, systemLoad1m = null, cpuTemperatureC = null,
            batteryPercent = 73, batteryTemperatureC = 31.5f, batteryVoltageMv = null,
            batteryHealth = null, isCharging = false, networkType = "Wi-Fi", localIpAddress = null,
            internetValidated = true, wifiSignalDbm = null, networkRxBytesSinceBoot = null,
            networkTxBytesSinceBoot = null,
        )
        try {
            kotlinx.coroutines.runBlocking { original.monitoringDao().insertSnapshot(row) }
            original.close()
            val reopened = Room.databaseBuilder(context, AppDatabase::class.java, name).build()
            try {
                val restored = kotlinx.coroutines.runBlocking { reopened.monitoringDao().snapshotsSince(0, 1).single() }
                assertEquals(row.capturedAt, restored.capturedAt)
                assertEquals(row.memoryAvailableBytes, restored.memoryAvailableBytes)
                assertEquals(row.batteryPercent, restored.batteryPercent)
            } finally {
                reopened.close()
            }
        } finally {
            runCatching { original.close() }
            context.deleteDatabase(name)
        }
    }
}
