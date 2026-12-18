package com.luiggi.cloud.services

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import com.luiggi.cloud.data.ServiceConfiguration
import com.luiggi.cloud.data.database.ServiceCheckEntity
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL

object ServiceStatus {
    const val ONLINE = "ONLINE"
    const val DEGRADED = "DEGRADED"
    const val OFFLINE = "OFFLINE"
    const val NOT_CONFIGURED = "NOT_CONFIGURED"
    const val INSTALLED = "INSTALLED"
    const val NOT_INSTALLED = "NOT_INSTALLED"
}

class ServiceProbe(private val context: Context) {
    suspend fun checkAll(configuration: ServiceConfiguration): List<ServiceCheckEntity> = withContext(Dispatchers.IO) {
        buildList {
            add(if (configuration.n8nEnabled) checkN8n(configuration) else notConfigured("n8n", "n8n", "Endpoint ainda não configurado"))
            add(if (configuration.sshEnabled) checkSsh(configuration.sshPort) else notConfigured("ssh", "SSH", "Porta ainda não configurada"))
            add(checkTermuxPackage())
        }
    }

    private fun checkN8n(configuration: ServiceConfiguration): ServiceCheckEntity {
        val path = configuration.n8nPath.let { if (it.startsWith('/')) it else "/$it" }
        val address = "http://localhost:${configuration.n8nPort}$path"
        val started = System.nanoTime()
        var connection: HttpURLConnection? = null
        return try {
            connection = (URL(address).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = TIMEOUT_MS
                readTimeout = TIMEOUT_MS
                instanceFollowRedirects = false
                setRequestProperty("Accept", "application/json, text/plain, */*")
            }
            val code = connection.responseCode
            val elapsed = (System.nanoTime() - started) / 1_000_000L
            ServiceCheckEntity(
                serviceKey = "n8n",
                displayName = "n8n",
                address = address,
                status = if (code in 200..299) ServiceStatus.ONLINE else ServiceStatus.DEGRADED,
                responseMillis = elapsed,
                checkedAt = System.currentTimeMillis(),
                detail = if (code in 200..299) "HTTP $code" else "Endpoint respondeu HTTP $code",
            )
        } catch (error: Exception) {
            ServiceCheckEntity(
                serviceKey = "n8n",
                displayName = "n8n",
                address = address,
                status = ServiceStatus.OFFLINE,
                responseMillis = (System.nanoTime() - started) / 1_000_000L,
                checkedAt = System.currentTimeMillis(),
                detail = error.message?.take(160) ?: "Sem resposta",
            )
        } finally {
            connection?.disconnect()
        }
    }

    private fun checkSsh(port: Int): ServiceCheckEntity {
        val address = "localhost:$port"
        val started = System.nanoTime()
        return try {
            Socket().use { socket -> socket.connect(InetSocketAddress("127.0.0.1", port), TIMEOUT_MS) }
            ServiceCheckEntity(
                serviceKey = "ssh",
                displayName = "SSH",
                address = address,
                status = ServiceStatus.ONLINE,
                responseMillis = (System.nanoTime() - started) / 1_000_000L,
                checkedAt = System.currentTimeMillis(),
                detail = "Porta TCP acessível",
            )
        } catch (error: Exception) {
            ServiceCheckEntity(
                serviceKey = "ssh",
                displayName = "SSH",
                address = address,
                status = ServiceStatus.OFFLINE,
                responseMillis = (System.nanoTime() - started) / 1_000_000L,
                checkedAt = System.currentTimeMillis(),
                detail = error.message?.take(160) ?: "Porta inacessível",
            )
        }
    }

    @Suppress("DEPRECATION")
    private fun checkTermuxPackage(): ServiceCheckEntity {
        val installed = try {
            if (Build.VERSION.SDK_INT >= 33) {
                context.packageManager.getPackageInfo("com.termux", PackageManager.PackageInfoFlags.of(0))
            } else {
                context.packageManager.getPackageInfo("com.termux", 0)
            }
            true
        } catch (_: PackageManager.NameNotFoundException) {
            false
        } catch (_: RuntimeException) {
            false
        }
        return ServiceCheckEntity(
            serviceKey = "termux",
            displayName = "Termux",
            address = "com.termux",
            status = if (installed) ServiceStatus.NOT_CONFIGURED else ServiceStatus.NOT_INSTALLED,
            responseMillis = null,
            checkedAt = System.currentTimeMillis(),
            detail = if (installed) "Aplicativo instalado; estado dos processos não é acessível ao Android" else "Pacote não encontrado",
        )
    }

    private fun notConfigured(key: String, name: String, detail: String) = ServiceCheckEntity(
        serviceKey = key,
        displayName = name,
        address = "",
        status = ServiceStatus.NOT_CONFIGURED,
        responseMillis = null,
        checkedAt = System.currentTimeMillis(),
        detail = detail,
    )

    companion object {
        private const val TIMEOUT_MS = 2_500
    }
}
