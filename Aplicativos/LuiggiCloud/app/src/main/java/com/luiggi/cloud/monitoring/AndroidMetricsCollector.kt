package com.luiggi.cloud.monitoring

import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.TrafficStats
import android.net.wifi.WifiManager
import android.os.BatteryManager
import android.os.Build
import android.os.Environment
import android.os.SystemClock
import android.os.StatFs
import java.io.File
import java.util.Locale

class AndroidMetricsCollector(context: Context) {
    private val appContext = context.applicationContext
    private var priorCpuTicks: CpuTicks? = null

    @Synchronized
    fun collect(): MetricSnapshot {
        val now = System.currentTimeMillis()
        val memory = memoryMetrics()
        val storage = storageMetrics()
        val battery = batteryMetrics()
        val network = networkMetrics()

        return MetricSnapshot(
            capturedAt = now,
            uptimeSeconds = SystemClock.elapsedRealtime() / 1_000L,
            memoryTotalBytes = memory.total,
            memoryAvailableBytes = memory.available,
            swapTotalBytes = readMemInfoBytes("SwapTotal"),
            swapFreeBytes = readMemInfoBytes("SwapFree"),
            storageTotalBytes = storage.first,
            storageAvailableBytes = storage.second,
            cpuUsagePercent = cpuUsagePercent(),
            cpuFrequencyKhz = readLongFile("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"),
            systemLoad1m = readSystemLoad(),
            cpuTemperatureC = readCpuTemperatureC(),
            batteryPercent = battery.percent,
            batteryTemperatureC = battery.temperatureC,
            batteryVoltageMv = battery.voltageMv,
            batteryHealth = battery.health,
            isCharging = battery.isCharging,
            networkType = network.type,
            localIpAddress = network.localAddress,
            internetValidated = network.internetValidated,
            wifiSignalDbm = wifiSignalDbm(),
            networkRxBytesSinceBoot = availableTrafficStat(TrafficStats.getTotalRxBytes()),
            networkTxBytesSinceBoot = availableTrafficStat(TrafficStats.getTotalTxBytes()),
        )
    }

    private data class MemoryValues(val total: Long?, val available: Long?)

    private fun memoryMetrics(): MemoryValues {
        val manager = appContext.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
            ?: return MemoryValues(null, null)
        return try {
            ActivityManager.MemoryInfo().let { info ->
                manager.getMemoryInfo(info)
                MemoryValues(info.totalMem.takeIf { it > 0L }, info.availMem.takeIf { it >= 0L })
            }
        } catch (_: RuntimeException) {
            MemoryValues(null, null)
        }
    }

    private fun storageMetrics(): Pair<Long?, Long?> = try {
        val stat = StatFs(Environment.getDataDirectory().absolutePath)
        val blockSize = stat.blockSizeLong
        (stat.blockCountLong * blockSize) to (stat.availableBlocksLong * blockSize)
    } catch (_: RuntimeException) {
        null to null
    }

    private data class BatteryValues(
        val percent: Int?,
        val temperatureC: Float?,
        val voltageMv: Int?,
        val health: String?,
        val isCharging: Boolean?,
    )

    private fun batteryMetrics(): BatteryValues {
        val intent = try {
            appContext.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        } catch (_: RuntimeException) {
            null
        } ?: return BatteryValues(null, null, null, null, null)

        val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
        val percent = if (level >= 0 && scale > 0) ((level * 100f) / scale).toInt().coerceIn(0, 100) else null
        val tenthsC = intent.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE)
        val temp = if (tenthsC != Int.MIN_VALUE) tenthsC / 10f else null
        val voltage = intent.getIntExtra(BatteryManager.EXTRA_VOLTAGE, -1).takeIf { it > 0 }
        val health = when (intent.getIntExtra(BatteryManager.EXTRA_HEALTH, -1)) {
            BatteryManager.BATTERY_HEALTH_GOOD -> "Boa"
            BatteryManager.BATTERY_HEALTH_OVERHEAT -> "Superaquecida"
            BatteryManager.BATTERY_HEALTH_DEAD -> "Sem funcionamento"
            BatteryManager.BATTERY_HEALTH_OVER_VOLTAGE -> "Sobretensão"
            BatteryManager.BATTERY_HEALTH_COLD -> "Fria"
            BatteryManager.BATTERY_HEALTH_UNSPECIFIED_FAILURE -> "Falha reportada"
            else -> null
        }
        val status = intent.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
        val plugged = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0)
        val charging = when {
            status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL -> true
            status == BatteryManager.BATTERY_STATUS_DISCHARGING || plugged == 0 -> false
            else -> null
        }
        return BatteryValues(percent, temp, voltage, health, charging)
    }

    private data class NetworkValues(
        val type: String?,
        val localAddress: String?,
        val internetValidated: Boolean?,
    )

    private fun networkMetrics(): NetworkValues {
        val manager = appContext.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
            ?: return NetworkValues(null, null, null)
        return try {
            val active = manager.activeNetwork ?: return NetworkValues("Desconectado", null, false)
            val capabilities = manager.getNetworkCapabilities(active)
            val type = when {
                capabilities == null -> null
                capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "Wi-Fi"
                capabilities.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Dados móveis"
                capabilities.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "Ethernet"
                capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN) -> "VPN"
                else -> "Outra rede"
            }
            val properties = manager.getLinkProperties(active)
            val address = properties?.linkAddresses
                ?.asSequence()
                ?.map { it.address }
                ?.firstOrNull { !it.isLoopbackAddress && !it.isLinkLocalAddress }
                ?.hostAddress
            val validated = capabilities?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
            NetworkValues(type, address, validated)
        } catch (_: RuntimeException) {
            NetworkValues(null, null, null)
        }
    }

    @Suppress("DEPRECATION")
    private fun wifiSignalDbm(): Int? {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) return null
        return try {
            val manager = appContext.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
            manager?.connectionInfo?.rssi?.takeIf { it in -127..0 }
        } catch (_: SecurityException) {
            null
        } catch (_: RuntimeException) {
            null
        }
    }

    private fun cpuUsagePercent(): Float? {
        val current = readCpuTicks() ?: return null
        val previous = priorCpuTicks
        priorCpuTicks = current
        if (previous == null) return null
        val total = current.total - previous.total
        val idle = current.idle - previous.idle
        if (total <= 0L) return null
        return (((total - idle).coerceAtLeast(0L).toDouble() / total) * 100.0)
            .toFloat()
            .coerceIn(0f, 100f)
    }

    private data class CpuTicks(val total: Long, val idle: Long)

    private fun readCpuTicks(): CpuTicks? {
        return try {
            val firstLine = File("/proc/stat").useLines { it.firstOrNull() } ?: return null
            val values = firstLine.trim().split(Regex("\\s+")).drop(1).mapNotNull(String::toLongOrNull)
            if (values.size < 4) return null
            CpuTicks(values.sum(), values[3] + (values.getOrNull(4) ?: 0L))
        } catch (_: Exception) {
            null
        }
    }

    private fun readMemInfoBytes(key: String): Long? = try {
        val line = File("/proc/meminfo").useLines { lines -> lines.firstOrNull { it.startsWith("$key:") } }
            ?: return null
        line.substringAfter(':').trim().split(Regex("\\s+")).firstOrNull()?.toLongOrNull()?.times(1024L)
    } catch (_: Exception) {
        null
    }

    private fun readSystemLoad(): Float? = try {
        File("/proc/loadavg").readText().trim().split(Regex("\\s+"))
            .firstOrNull()?.toFloatOrNull()?.takeIf { it >= 0f }
    } catch (_: Exception) {
        null
    }

    private fun readLongFile(path: String): Long? = try {
        File(path).readText().trim().toLongOrNull()?.takeIf { it > 0L }
    } catch (_: Exception) {
        null
    }

    private fun readCpuTemperatureC(): Float? {
        val zones = File("/sys/class/thermal").listFiles { file -> file.name.startsWith("thermal_zone") }
            ?: return null
        for (zone in zones) {
            try {
                val type = File(zone, "type").readText().trim().lowercase(Locale.US)
                if (!type.contains("cpu") && !type.contains("soc") && !type.contains("ap_thermal")) continue
                val raw = File(zone, "temp").readText().trim().toFloatOrNull() ?: continue
                val celsius = if (raw > 1_000f) raw / 1_000f else raw
                if (celsius in -20f..150f) return celsius
            } catch (_: Exception) {
                // Sensor files are often hidden by the Android sandbox; leave the value unavailable.
            }
        }
        return null
    }

    private fun availableTrafficStat(value: Long): Long? = value.takeIf { it >= 0L && it != TrafficStats.UNSUPPORTED.toLong() }
}
