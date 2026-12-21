package com.luiggi.cloud.services

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.luiggi.cloud.data.CloudPreferences
import com.luiggi.cloud.data.MonitoringRepository

class MonitoringWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result = try {
        MonitoringRepository(applicationContext).also { repository ->
            repository.sampleAndStore()
            repository.pollRemoteAndStore()
        }
        Result.success()
    } catch (_: Exception) {
        Result.retry()
    }
}

object MonitoringScheduler {
    private const val PERIODIC_NAME = "luiggi_cloud_periodic_monitoring"

    fun enable(context: Context) {
        val periodic = androidx.work.PeriodicWorkRequestBuilder<MonitoringWorker>(15, java.util.concurrent.TimeUnit.MINUTES)
            .addTag(PERIODIC_NAME)
            .build()
        androidx.work.WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
            PERIODIC_NAME,
            androidx.work.ExistingPeriodicWorkPolicy.UPDATE,
            periodic,
        )
    }

    fun disable(context: Context) {
        androidx.work.WorkManager.getInstance(context.applicationContext).cancelUniqueWork(PERIODIC_NAME)
    }
}
