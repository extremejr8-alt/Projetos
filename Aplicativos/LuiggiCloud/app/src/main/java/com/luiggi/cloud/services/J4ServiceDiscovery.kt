package com.luiggi.cloud.services

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.coroutines.resume

data class DiscoveredJ4(val id: String, val name: String, val host: String, val port: Int)

/** Bounded Android NSD browse. Advertised metadata contains no authentication material. */
object J4ServiceDiscovery {
    suspend fun find(context: Context, durationMillis: Long = 5_000): List<DiscoveredJ4> {
        val manager = context.applicationContext.getSystemService(Context.NSD_SERVICE) as NsdManager
        val found = CopyOnWriteArrayList<DiscoveredJ4>()
        return withTimeoutOrNull(durationMillis + 1_000) {
            suspendCancellableCoroutine { continuation ->
                val listener = object : NsdManager.DiscoveryListener {
                    override fun onDiscoveryStarted(serviceType: String) = Unit
                    override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) { if (continuation.isActive) continuation.resume(emptyList()) }
                    override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) = Unit
                    override fun onDiscoveryStopped(serviceType: String) = Unit
                    override fun onServiceLost(serviceInfo: NsdServiceInfo) = Unit
                    override fun onServiceFound(serviceInfo: NsdServiceInfo) {
                        if (!serviceInfo.serviceType.contains("_luiggi-cloud._tcp")) return
                        manager.resolveService(serviceInfo, object : NsdManager.ResolveListener {
                            override fun onResolveFailed(info: NsdServiceInfo, errorCode: Int) = Unit
                            override fun onServiceResolved(info: NsdServiceInfo) {
                                val id = info.attributes["id"]?.toString(Charsets.UTF_8) ?: return
                                val name = info.attributes["name"]?.toString(Charsets.UTF_8) ?: info.serviceName
                                val host = info.host?.hostAddress ?: return
                                if (continuation.isActive) found.add(DiscoveredJ4(id, name, host, info.port))
                            }
                        })
                    }
                }
                continuation.invokeOnCancellation { runCatching { manager.stopServiceDiscovery(listener) } }
                try { manager.discoverServices("_luiggi-cloud._tcp.", NsdManager.PROTOCOL_DNS_SD, listener) }
                catch (_: RuntimeException) { if (continuation.isActive) continuation.resume(emptyList()) }
                CoroutineScope(continuation.context).launch {
                    delay(durationMillis)
                    runCatching { manager.stopServiceDiscovery(listener) }
                    if (continuation.isActive) continuation.resume(found.distinctBy { it.id })
                }
            }
        } ?: found.distinctBy { it.id }
    }
}
