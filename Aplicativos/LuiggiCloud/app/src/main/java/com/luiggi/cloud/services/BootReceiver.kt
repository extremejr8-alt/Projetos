package com.luiggi.cloud.services

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import com.luiggi.cloud.data.CloudPreferences

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        if (intent?.action != Intent.ACTION_BOOT_COMPLETED && intent?.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        if (!CloudPreferences(context).monitoringEnabled) return

        MonitoringScheduler.enable(context)
        try {
            ContextCompat.startForegroundService(
                context,
                Intent(context, MonitoringService::class.java).setAction(MonitoringService.ACTION_START),
            )
        } catch (_: RuntimeException) {
            // Android versions that restrict FGS starts still retain the periodic WorkManager job.
        }
    }
}
