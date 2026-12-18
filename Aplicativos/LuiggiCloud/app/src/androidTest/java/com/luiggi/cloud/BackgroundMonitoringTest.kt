package com.luiggi.cloud

import androidx.test.core.app.ApplicationProvider
import android.content.Context
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.luiggi.cloud.services.MonitoringScheduler
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class BackgroundMonitoringTest {
    @Test fun periodicCollectionIsRegisteredAndCanBeStopped() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        MonitoringScheduler.enable(context)
        val manager = WorkManager.getInstance(context)
        val scheduled = manager.getWorkInfosByTag("luiggi_cloud_periodic_monitoring").get(10, TimeUnit.SECONDS)
        assertTrue(scheduled.any { it.state == WorkInfo.State.ENQUEUED || it.state == WorkInfo.State.RUNNING })

        MonitoringScheduler.disable(context)
        val stopped = manager.getWorkInfosByTag("luiggi_cloud_periodic_monitoring").get(10, TimeUnit.SECONDS)
        assertTrue(stopped.all { it.state == WorkInfo.State.CANCELLED })
    }
}
