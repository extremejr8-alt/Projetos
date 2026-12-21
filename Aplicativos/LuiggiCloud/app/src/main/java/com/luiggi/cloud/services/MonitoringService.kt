package com.luiggi.cloud.services

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.luiggi.cloud.data.CloudPreferences
import com.luiggi.cloud.data.MonitoringRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class MonitoringService : Service() {
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var monitoringJob: Job? = null

    override fun onCreate() {
        super.onCreate()
        AlertNotifications.createChannels(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            CloudPreferences(this).monitoringEnabled = false
            MonitoringScheduler.disable(this)
            stopSelf()
            return START_NOT_STICKY
        }

        try {
            ServiceCompat.startForeground(
                this,
                AlertNotifications.FOREGROUND_NOTIFICATION_ID,
                AlertNotifications.foregroundNotification(this),
                if (android.os.Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0,
            )
        } catch (_: SecurityException) {
            stopSelf()
            return START_NOT_STICKY
        } catch (_: IllegalArgumentException) {
            stopSelf()
            return START_NOT_STICKY
        }

        if (monitoringJob?.isActive != true) {
            monitoringJob = serviceScope.launch {
                val repository = MonitoringRepository(applicationContext)
                while (isActive) {
                    try {
                        repository.sampleAndStore()
                        repository.pollRemoteAndStore()
                    } catch (error: CancellationException) {
                        throw error
                    } catch (_: Exception) {
                        // WorkManager remains the retry path if a collection fails.
                    }
                    delay(CloudPreferences(applicationContext).sampleIntervalSeconds * 1_000L)
                }
            }
        }
        MonitoringScheduler.enable(this)
        return START_STICKY
    }

    override fun onDestroy() {
        monitoringJob?.cancel()
        serviceScope.cancel()
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val ACTION_START = "com.luiggi.cloud.action.START_MONITORING"
        const val ACTION_STOP = "com.luiggi.cloud.action.STOP_MONITORING"

        fun start(context: Context) {
            CloudPreferences(context).monitoringEnabled = true
            MonitoringScheduler.enable(context)
            ContextCompat.startForegroundService(
                context,
                Intent(context, MonitoringService::class.java).setAction(ACTION_START),
            )
        }

        fun stop(context: Context) {
            context.startService(Intent(context, MonitoringService::class.java).setAction(ACTION_STOP))
        }
    }
}
