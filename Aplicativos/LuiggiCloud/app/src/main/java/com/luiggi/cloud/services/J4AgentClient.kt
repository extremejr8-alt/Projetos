package com.luiggi.cloud.services

import org.json.JSONObject
import com.luiggi.cloud.data.database.MetricSnapshotEntity
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

data class J4Metrics(val deviceId: String, val deviceName: String, val agentVersion: String, val collectedAt: Long, val values: JSONObject, val services: List<JSONObject>)

fun J4Metrics.toSnapshotEntity() = MetricSnapshotEntity(
    sourceDeviceId=deviceId, deviceName=deviceName, agentVersion=agentVersion, capturedAt=collectedAt,
    uptimeSeconds=values.optLongOrNull("uptimeSeconds") ?: 0L, uptimeAvailable=values.optLongOrNull("uptimeSeconds") != null,
    memoryTotalBytes=values.optLongOrNull("memoryTotalBytes"), memoryAvailableBytes=values.optLongOrNull("memoryAvailableBytes"),
    swapTotalBytes=values.optLongOrNull("swapTotalBytes"), swapFreeBytes=values.optLongOrNull("swapFreeBytes"),
    storageTotalBytes=values.optLongOrNull("storageTotalBytes"), storageAvailableBytes=values.optLongOrNull("storageAvailableBytes"),
    cpuUsagePercent=values.optDoubleOrNull("cpuUsagePercent")?.toFloat(), cpuFrequencyKhz=null,
    systemLoad1m=values.optDoubleOrNull("systemLoad1m")?.toFloat(), cpuTemperatureC=values.optDoubleOrNull("cpuTemperatureC")?.toFloat(),
    batteryPercent=values.optLongOrNull("batteryPercent")?.toInt(), batteryTemperatureC=values.optDoubleOrNull("batteryTemperatureC")?.toFloat(),
    batteryVoltageMv=values.optLongOrNull("batteryVoltageMv")?.toInt(), batteryHealth=values.optString("batteryHealth").takeIf { it.isNotBlank() },
    isCharging=values.optBooleanOrNull("isCharging"), networkType=values.optString("networkType").takeIf { it.isNotBlank() },
    localIpAddress=values.optString("localIpAddress").takeIf { it.isNotBlank() }, internetValidated=values.optBooleanOrNull("internetValidated"),
    wifiSignalDbm=values.optLongOrNull("wifiSignalDbm")?.toInt(), networkRxBytesSinceBoot=null, networkTxBytesSinceBoot=null,
)

private fun JSONObject.optLongOrNull(key: String): Long? = if (!has(key) || isNull(key)) null else optLong(key)
private fun JSONObject.optDoubleOrNull(key: String): Double? = if (!has(key) || isNull(key)) null else optDouble(key)
private fun JSONObject.optBooleanOrNull(key: String): Boolean? = if (!has(key) || isNull(key)) null else optBoolean(key)

fun JSONObject.catalogDetail(): String = buildList {
    optString("detail").takeIf { it.isNotBlank() }?.let(::add)
    optString("discoverySource").takeIf { it.isNotBlank() }?.let { add("Origem: $it") }
    optInt("pid").takeIf { it > 0 }?.let { add("PID: $it") }
    optInt("port").takeIf { it > 0 }?.let { add("Porta: $it") }
    optString("installPath").takeIf { it.isNotBlank() }?.let { add("Caminho: $it") }
    optDouble("cpuUsagePercent").takeIf { it > 0.0 }?.let { add("CPU: ${"%.1f".format(it)}%") }
    optLong("memoryBytes").takeIf { it > 0L }?.let { add("RAM: $it bytes") }
}.joinToString(" · ").take(500)

/** Client for the authenticated read-only Termux agent. Never logs credentials or response bodies. */
object J4AgentClient {
    fun fetch(host: String, port: Int, keyHex: String, timeoutMillis: Int): J4Metrics {
        require(host.isNotBlank() && port in 1..65535)
        val key = keyHex.trim().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        require(key.size == 32) { "A chave do agente deve ter 64 caracteres hexadecimais" }
        val path = "/api/v1/metrics"
        val timestamp = (System.currentTimeMillis() / 1000).toString()
        val nonce = UUID.randomUUID().toString().replace("-", "")
        val connection = URL("http://${host.trim()}:$port$path").openConnection() as HttpURLConnection
        try {
            connection.requestMethod = "GET"
            connection.connectTimeout = timeoutMillis.coerceIn(1000, 15000)
            connection.readTimeout = timeoutMillis.coerceIn(1000, 15000)
            connection.setRequestProperty("X-Luiggi-Timestamp", timestamp)
            connection.setRequestProperty("X-Luiggi-Nonce", nonce)
            connection.setRequestProperty("X-Luiggi-Signature", hmac(key, "$timestamp\n$nonce\nGET\n$path".toByteArray()))
            val code = connection.responseCode
            if (code == 401) error("AUTH_ERROR")
            if (code != 200) error("HTTP_$code")
            val body = connection.inputStream.use { it.readBytes() }
            val responseStamp = connection.getHeaderField("X-Luiggi-Timestamp") ?: error("BAD_SIGNATURE")
            val responseNonce = connection.getHeaderField("X-Luiggi-Nonce") ?: error("BAD_SIGNATURE")
            val digest = MessageDigest.getInstance("SHA-256").digest(body).joinToString("") { "%02x".format(it) }
            val expected = hmac(key, "$responseStamp\n$responseNonce\n$digest".toByteArray())
            val actual = connection.getHeaderField("X-Luiggi-Signature") ?: error("BAD_SIGNATURE")
            require(MessageDigest.isEqual(expected.toByteArray(), actual.toByteArray()) && responseStamp == timestamp && responseNonce == nonce) { "BAD_SIGNATURE" }
            val json = JSONObject(String(body, Charsets.UTF_8))
            require(json.optString("source") == "android-host") { "INVALID_SOURCE" }
            val device = json.getJSONObject("device")
            val id = device.getString("id")
            val values = json.optJSONObject("metrics") ?: JSONObject()
            json.optJSONObject("system")?.let { system -> system.keys().forEach { keyName -> values.put(keyName, system.opt(keyName)) } }
            return J4Metrics(id, device.optString("name", "Android host"), device.optString("agentVersion"), json.getLong("collectedAt"), values, json.optJSONArray("services")?.let { a -> (0 until a.length()).map { a.getJSONObject(it) } } ?: emptyList())
        } finally { connection.disconnect() }
    }

    private fun hmac(key: ByteArray, message: ByteArray): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        return mac.doFinal(message).joinToString("") { "%02x".format(it) }
    }
}
