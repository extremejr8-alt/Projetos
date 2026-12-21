package com.luiggi.cloud

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.compose.ui.res.painterResource
import androidx.core.content.ContextCompat
import com.luiggi.cloud.data.AlertThresholds
import com.luiggi.cloud.data.CloudPreferences
import com.luiggi.cloud.data.DashboardLayout
import com.luiggi.cloud.data.MonitoringRepository
import com.luiggi.cloud.data.ServiceConfiguration
import com.luiggi.cloud.data.database.AlertEventEntity
import com.luiggi.cloud.data.database.MetricSnapshotEntity
import com.luiggi.cloud.data.database.ServiceCheckEntity
import com.luiggi.cloud.services.MonitoringService
import com.luiggi.cloud.services.toSnapshotEntity
import com.luiggi.cloud.services.J4ServiceDiscovery
import com.luiggi.cloud.services.catalogDetail
import com.luiggi.cloud.ui.theme.LuiggiCloudTheme
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.first
import java.text.DateFormat
import java.util.Date
import java.util.Locale
import org.json.JSONObject

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { LuiggiCloudTheme { LuiggiCloudApp() } }
    }
}

private enum class CloudPage(val label: String, val icon: Int) {
    HOME("Início", R.drawable.home_icon),
    SERVICES("Serviços", R.drawable.services_icon),
    HISTORY("Histórico", R.drawable.history_icon),
    ALERTS("Alertas", R.drawable.alerts_icon),
    SETTINGS("Ajustes", R.drawable.settings_icon),
}

@Composable
private fun LuiggiCloudApp() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val repository = remember { MonitoringRepository(context) }
    val preferences = remember { CloudPreferences(context) }
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf(CloudPage.HOME) }
    var snapshot by remember { mutableStateOf<MetricSnapshotEntity?>(null) }
    var samples by remember { mutableStateOf<List<MetricSnapshotEntity>>(emptyList()) }
    var activeAlerts by remember { mutableStateOf<List<AlertEventEntity>>(emptyList()) }
    var recentAlerts by remember { mutableStateOf<List<AlertEventEntity>>(emptyList()) }
    var checks by remember { mutableStateOf<Map<String, ServiceCheckEntity>>(emptyMap()) }
    var monitoring by remember { mutableStateOf(preferences.monitoringEnabled) }
    var dashboardLayout by remember { mutableStateOf(preferences.dashboardLayout()) }
    var trustedIdState by remember { mutableStateOf(preferences.trustedDeviceId) }
    var loading by remember { mutableStateOf(true) }
    var message by remember { mutableStateOf<String?>(null) }
    val snackbar = remember { SnackbarHostState() }
    var startAfterPermission by remember { mutableStateOf(false) }
    var j4Status by remember { mutableStateOf(if (preferences.j4Host.isBlank() || preferences.j4Key.isBlank()) "NOT_CONFIGURED" else "DISCONNECTED") }
    var j4DeviceName by remember { mutableStateOf<String?>(null) }

    val permissionRequest = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (startAfterPermission && granted) runCatching { MonitoringService.start(context); monitoring = true }
            .onFailure { message = "O Android não permitiu iniciar o monitoramento" }
        else if (startAfterPermission) message = "Ative as notificações para iniciar a coleta contínua"
        startAfterPermission = false
    }
    fun setMonitoring(enabled: Boolean) {
        if (!enabled) {
            runCatching { MonitoringService.stop(context); monitoring = false }
                .onFailure { message = "Não foi possível parar o monitoramento" }
        } else if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            startAfterPermission = true
            permissionRequest.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            runCatching { MonitoringService.start(context); monitoring = true }
                .onFailure { message = "Não foi possível iniciar. Confira as notificações e restrições de bateria." }
        }
    }

    fun refreshAll() {
        scope.launch {
            loading = true
            if (preferences.j4Host.isBlank() || preferences.j4Key.isBlank()) {
                snapshot = null; samples = emptyList(); checks = emptyMap(); j4Status = "NOT_CONFIGURED"
            } else {
                val previousStatus = j4Status
                j4Status = "CONNECTING"
                runCatching { repository.pollRemoteAndStore() }
                    .onSuccess { response -> if (response == null) { j4Status = previousStatus; return@onSuccess }
                        if (preferences.trustedDeviceId.isNotBlank() && preferences.trustedDeviceId != response.deviceId) {
                            snapshot = null; samples = emptyList(); checks = emptyMap(); j4Status = "IDENTITY_MISMATCH"
                        } else {
                            preferences.trustedDeviceId = response.deviceId
                            trustedIdState = response.deviceId
                            j4DeviceName = response.deviceName
                            val remote = response.toSnapshotEntity()
                            samples = repository.historyForDevice(response.deviceId, System.currentTimeMillis() - DAY_MS).first()
                            snapshot = samples.lastOrNull() ?: remote
                            checks = response.services.associate { item -> val key=item.optString("key"); key to ServiceCheckEntity(serviceKey=key,displayName=item.optString("name",key),address=item.optString("address"),status=item.optString("status","UNKNOWN"),responseMillis=item.optNullableLong("responseMillis"),checkedAt=item.optLong("checkedAt",response.collectedAt),detail=item.catalogDetail(),sourceDeviceId=response.deviceId) }
                            j4Status = if (System.currentTimeMillis() - response.collectedAt > preferences.sampleIntervalSeconds * 2000L) "STALE" else "CONNECTED"
                        }
                    }
                    .onFailure { error -> snapshot = null; j4Status = when(error.message) { "AUTH_ERROR", "BAD_SIGNATURE" -> "AUTH_ERROR"; "IDENTITY_MISMATCH" -> "IDENTITY_MISMATCH"; else -> if (error is java.net.SocketTimeoutException) "TIMEOUT" else "DISCONNECTED" } }
            }
            loading = false
        }
    }

    LaunchedEffect(trustedIdState) {
        val savedHostId = trustedIdState
        if (savedHostId.isNotBlank()) {
            launch { repository.historyForDevice(savedHostId, System.currentTimeMillis() - DAY_MS).collect { history -> samples = history; snapshot = history.lastOrNull() } }
            launch { repository.serviceCatalog(savedHostId).collect { rows -> checks = rows.distinctBy { it.serviceKey }.associateBy { it.serviceKey } } }
        }
    }
    LaunchedEffect(Unit) {
        refreshAll()
    }
    LaunchedEffect(monitoring, trustedIdState) {
        if (monitoring && trustedIdState.isNotBlank()) {
            while (true) {
                kotlinx.coroutines.delay(preferences.sampleIntervalSeconds * 1_000L)
                refreshAll()
            }
        }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = {
            NavigationBar(containerColor = MaterialTheme.colorScheme.surface, tonalElevation = 0.dp) {
                CloudPage.entries.forEach { destination ->
                    NavigationBarItem(
                        modifier = Modifier.testTag("nav_${destination.name}"),
                        selected = destination == page,
                        onClick = { page = destination },
                        icon = { Icon(painterResource(destination.icon), contentDescription = destination.label, tint = if (destination == page) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant) },
                        label = { Text(destination.label) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = MaterialTheme.colorScheme.primary,
                            selectedTextColor = MaterialTheme.colorScheme.primary,
                            indicatorColor = Color(0xFF123B31),
                            unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                        ),
                    )
                }
            }
        },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { insets ->
        Column(Modifier.fillMaxSize().padding(insets)) {
            AppHeader(page, activeAlerts.size, onAlerts = { page = CloudPage.ALERTS }, onSettings = { page = CloudPage.SETTINGS })
            when (page) {
                CloudPage.HOME -> HomeScreen(snapshot, samples, checks, monitoring, loading, j4Status, j4DeviceName, dashboardLayout, onMonitoring = ::setMonitoring, onHistory = { page = CloudPage.HISTORY }, onServices = { page = CloudPage.SERVICES })
                CloudPage.SERVICES -> ServicesScreen(checks, dashboardLayout, preferences.serviceConfiguration(), onLayoutChange = { layout ->
                    preferences.saveDashboardLayout(layout); dashboardLayout = layout
                }, onSave = { config ->
                    preferences.saveServiceConfiguration(config); message = "Configurações dos serviços salvas"; refreshAll()
                }, onCheck = ::refreshAll)
                CloudPage.HISTORY -> HistoryScreen(samples)
                CloudPage.ALERTS -> AlertsScreen(activeAlerts, recentAlerts, preferences, onSave = { message = "Limites de alerta salvos" }, onRequestNotifications = {
                    if (Build.VERSION.SDK_INT >= 33) permissionRequest.launch(Manifest.permission.POST_NOTIFICATIONS)
                })
                CloudPage.SETTINGS -> SettingsScreen(preferences, monitoring, dashboardLayout, onLayoutChange = { preferences.saveDashboardLayout(it); dashboardLayout = it }, onDiscover = {
                    scope.launch {
                        val results = J4ServiceDiscovery.find(context)
                        val found = results.firstOrNull { it.id == preferences.trustedDeviceId } ?: results.firstOrNull()
                        if (found == null) message = "Nenhum agente Luiggi Cloud encontrado nesta rede"
                        else { preferences.j4Host = found.host; preferences.j4Port = found.port; message = "Agente descoberto em ${found.host}:${found.port}; confirme a chave HMAC"; refreshAll() }
                    }
                }, onMonitoring = ::setMonitoring, onNavigate = { page = it }, onSave = { message = "Ajustes salvos"; refreshAll() }, onConnect = ::refreshAll, connectionStatus = j4Status, deviceName = j4DeviceName)
            }
        }
        message?.let { text -> LaunchedEffect(text) { snackbar.showSnackbar(text); message = null } }
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth().height(2.dp), color = MaterialTheme.colorScheme.primary, trackColor = Color.Transparent)
    }
}

@Composable
private fun AppHeader(page: CloudPage, alertCount: Int, onAlerts: () -> Unit, onSettings: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(start = 20.dp, top = 12.dp, end = 12.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(painterResource(R.drawable.server_icon), null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(30.dp))
        Column(Modifier.weight(1f).padding(start = 10.dp)) {
            Text("Luiggi Cloud", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            Text(if (page == CloudPage.HOME) "Servidor pessoal" else page.label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        IconButton(onClick = onAlerts) {
            BadgedBox(badge = { if (alertCount > 0) Badge { Text(alertCount.toString()) } }) {
                Icon(Icons.Default.Notifications, "Alertas")
            }
        }
        IconButton(onClick = onSettings) { Icon(Icons.Default.Settings, "Ajustes") }
    }
}

@Composable
private fun HomeScreen(
    snapshot: MetricSnapshotEntity?, history: List<MetricSnapshotEntity>, checks: Map<String, ServiceCheckEntity>, monitoring: Boolean, loading: Boolean, j4Status: String, j4DeviceName: String?, layout: DashboardLayout,
    onMonitoring: (Boolean) -> Unit, onHistory: () -> Unit, onServices: () -> Unit,
) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { ServerStatusCard(snapshot, checks, monitoring, loading, j4Status, j4DeviceName) }
        layout.sectionOrder.filter { it in layout.visibleSections }.forEach { section ->
            when (section) {
                "general" -> item { SectionHeading("Estado geral do J4", j4DeviceName ?: connectionStatusLabel(j4Status), Icons.Default.CheckCircle); Text("Origem: agente autenticado do host", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                "metrics" -> item {
                    SectionHeading("Métricas do J4", "${layout.metricOrder.count { it in layout.visibleMetrics }} visíveis", Icons.Default.Build)
                    val ids = layout.metricOrder.filter { it in layout.visibleMetrics }
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        ids.chunked(2).forEach { row ->
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                row.forEach { id ->
                                    val (title, value, detail, icon) = metricPresentation(id, snapshot)
                                    MetricCard(title, value, detail, icon, Modifier.weight(1f))
                                }
                                if (row.size == 1) Spacer(Modifier.weight(1f))
                            }
                        }
                    }
                }
                "services" -> item {
                    SectionHeading("Serviços", serviceSummary(checks), Icons.AutoMirrored.Filled.List, onClick = onServices)
                    val visibleServices = layout.serviceOrder.filter { it in layout.visibleServices }
                    if (visibleServices.isEmpty()) {
                        Text("Nenhum serviço selecionado para a tela inicial", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    } else {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) { visibleServices.forEach { key -> ServiceCompactRow(key, checks[key]) } }
                    }
                }
                "history" -> item { SectionHeading("Últimas 24 horas", "Ver histórico", Icons.Default.DateRange, onClick = onHistory); CompactHistoryCard(history) }
                "connectivity" -> item { InfoCard(Icons.Default.Place, "Conectividade", "${snapshot?.networkType ?: "Rede indisponível"} · ${snapshot?.localIpAddress ?: "IP indisponível"} · ${snapshot?.wifiSignalDbm?.let { "$it dBm" } ?: "Sinal indisponível"}") }
                "device" -> item { InfoCard(Icons.Default.Info, "Informações do dispositivo", "${j4DeviceName ?: "Host não identificado"} · ${snapshot?.agentVersion?.let { "Agente $it" } ?: "Versão indisponível"} · ${snapshot?.let { dateTime(it.capturedAt) } ?: "Sem coleta"}") }
            }
        }
    }
}

private data class MetricPresentation(val title: String, val value: String?, val detail: String?, val icon: Int)

private fun metricPresentation(id: String, s: MetricSnapshotEntity?): MetricPresentation = when (id) {
    "ram" -> MetricPresentation("RAM", s?.memoryPercent()?.let { "${it.toInt()}%" }, s?.let { "${bytes(it.memoryUsedBytesOrNull())} / ${bytes(it.memoryTotalBytes)}" }, R.drawable.memory_icon)
    "storage" -> MetricPresentation("Armazenamento", s?.storagePercent()?.let { "${it.toInt()}%" }, s?.let { "${bytes(it.storageUsedBytesOrNull())} / ${bytes(it.storageTotalBytes)}" }, R.drawable.storage_icon)
    "cpu" -> MetricPresentation("CPU", s?.cpuUsagePercent?.let { "${it.toInt()}%" }, if (s?.cpuUsagePercent == null) "Indisponível no host" else "Uso total", R.drawable.cpu_icon)
    "temperature" -> MetricPresentation("Temperatura", s?.batteryTemperatureC?.let { "${oneDecimal(it)} °C" }, "Bateria", R.drawable.temperature_icon)
    "battery" -> MetricPresentation("Bateria", s?.batteryPercent?.let { "$it%" }, s?.isCharging?.let { if (it) "Carregando" else "Descarregando" }, R.drawable.battery_icon)
    "wifi" -> MetricPresentation("Wi-Fi", s?.wifiSignalDbm?.let { "$it dBm" }, s?.networkType ?: "Indisponível", R.drawable.wifi_icon)
    "ip" -> MetricPresentation("Endereço IP", s?.localIpAddress, s?.networkType ?: "Indisponível", R.drawable.cloud_icon)
    else -> MetricPresentation("Tempo ligado", s?.takeIf { it.uptimeAvailable }?.let { duration(it.uptimeSeconds) }, s?.let { dateTime(it.capturedAt) } ?: "Indisponível", R.drawable.clock_icon)
}

@Composable
private fun ServerStatusCard(snapshot: MetricSnapshotEntity?, checks: Map<String, ServiceCheckEntity>, monitoring: Boolean, loading: Boolean, j4Status: String, j4DeviceName: String?) {
    val states = listOfNotNull(checks["n8n"], checks["ssh"]).map { it.status }
    val offline = states.any { it == "OFFLINE" }
    val uncertain = states.isEmpty() || states.any { it in setOf("CONNECTION_ERROR", "DEGRADED", "NOT_CONFIGURED") }
    val status = when (j4Status) { "CONNECTED" -> if (offline) "Serviço offline" else "Conectado"; "CONNECTING" -> "Conectando ao J4"; "AUTH_ERROR" -> "Falha de autenticação"; "TIMEOUT" -> "Timeout do J4"; "STALE" -> "Dados desatualizados"; "IDENTITY_MISMATCH" -> "Host diferente"; "NOT_CONFIGURED" -> "J4 não configurado"; else -> "J4 desconectado" }
    val color = when (j4Status) { "CONNECTED" -> if (offline) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary; "CONNECTING", "STALE" -> Color(0xFFFFC857); "NOT_CONFIGURED" -> MaterialTheme.colorScheme.onSurfaceVariant; else -> MaterialTheme.colorScheme.error }
    Card(
        shape = RoundedCornerShape(24.dp),
        colors = CardDefaults.cardColors(containerColor = Color.Transparent),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(Color(0xFF103C32), Color(0xFF102332), Color(0xFF111D2D)))).padding(18.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(Modifier.size(16.dp).clip(CircleShape).background(color))
            Column(Modifier.weight(1f).padding(start = 12.dp)) {
                Text(if (loading && snapshot == null) "Verificando J4" else status, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                Text(j4DeviceName ?: if (monitoring) "Atualização em segundo plano ativa" else "Configure o J4 em Ajustes", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Column(horizontalAlignment = Alignment.End) {
                Row(verticalAlignment = Alignment.CenterVertically) { Icon(Icons.Default.DateRange, null, modifier = Modifier.size(16.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant); Text("  Uptime", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Text(snapshot?.takeIf { it.uptimeAvailable }?.let { duration(it.uptimeSeconds) } ?: "Indisponível", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

@Composable
private fun MetricCard(title: String, value: String?, detail: String?, icon: Int, modifier: Modifier = Modifier) {
    Card(modifier = modifier, shape = RoundedCornerShape(19.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(painterResource(icon), null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(19.dp))
                Text(title, Modifier.padding(start = 8.dp), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            }
            Text(value ?: "Indisponível", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, maxLines = 1)
            if (detail != null) Text(detail, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            if (value?.endsWith('%') == true) {
                val progress = value.removeSuffix("%").toFloatOrNull()?.div(100f)?.coerceIn(0f, 1f) ?: 0f
                LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth().height(5.dp).clip(CircleShape), color = MaterialTheme.colorScheme.primary, trackColor = Color(0xFF344252))
            }
        }
    }
}

@Composable
private fun SectionHeading(title: String, subtitle: String, icon: ImageVector, onClick: (() -> Unit)? = null) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
        Text(title, Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        if (onClick != null) TextButton(onClick = onClick, contentPadding = PaddingValues(horizontal = 4.dp)) { Text(subtitle, style = MaterialTheme.typography.labelMedium) }
        else Text(subtitle, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
    }
}

@Composable
private fun ServiceCompactRow(key: String, check: ServiceCheckEntity?) {
    val config = when (key) { "n8n" -> "n8n"; "ssh" -> "SSH"; else -> "Termux Agent" }
    val status = check?.status ?: "NOT_CONFIGURED"
    val color = when (status) { "ONLINE" -> MaterialTheme.colorScheme.primary; "OFFLINE" -> MaterialTheme.colorScheme.error; "DEGRADED" -> Color(0xFFFFC857); else -> MaterialTheme.colorScheme.onSurfaceVariant }
    Card(shape = RoundedCornerShape(15.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(9.dp).clip(CircleShape).background(color))
            Text(config, Modifier.weight(1f).padding(start = 10.dp), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
            Text(statusLabel(status), color = color, style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
private fun ServicesScreen(checks: Map<String, ServiceCheckEntity>, layout: DashboardLayout, initial: ServiceConfiguration, onLayoutChange: (DashboardLayout) -> Unit, onSave: (ServiceConfiguration) -> Unit, onCheck: () -> Unit) {
    var configuring by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }
    var statusFilter by remember { mutableStateOf("ALL") }
    var selected by remember { mutableStateOf<ServiceCheckEntity?>(null) }
    val catalog = checks.values.filter { it.displayName.contains(query, ignoreCase = true) || it.serviceKey.contains(query, ignoreCase = true) }
        .filter { statusFilter == "ALL" || (statusFilter == "ACTIVE" && it.status == "ONLINE") || (statusFilter == "INACTIVE" && it.status != "ONLINE") }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Text("Serviços monitorados", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold); Text("Estado confirmado na última verificação", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                IconButton(onClick = onCheck) { Icon(Icons.Default.Refresh, "Verificar agora", tint = MaterialTheme.colorScheme.primary) }
            }
        }
        item { OutlinedTextField(query, { query = it }, modifier = Modifier.fillMaxWidth(), singleLine = true, label = { Text("Pesquisar serviços") }) }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(statusFilter == "ALL", { statusFilter = "ALL" }, label = { Text("Todos") })
                FilterChip(statusFilter == "ACTIVE", { statusFilter = "ACTIVE" }, label = { Text("Ativos") })
                FilterChip(statusFilter == "INACTIVE", { statusFilter = "INACTIVE" }, label = { Text("Inativos") })
            }
        }
        if (catalog.isEmpty()) item { InfoCard(Icons.Default.Info, "Nenhum serviço descoberto", "Abra o agente Termux e atualize o catálogo.") }
        items(catalog, key = { it.serviceKey }) { check ->
            ServiceDetailCard(
                check,
                shownOnHome = check.serviceKey in layout.visibleServices,
                onShownOnHomeChange = { shown ->
                    onLayoutChange(layout.copy(visibleServices = if (shown) layout.visibleServices + check.serviceKey else layout.visibleServices - check.serviceKey))
                },
                onClick = { selected = check },
            )
        }
        item {
            Button(onClick = { configuring = true }, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
                Icon(Icons.Default.Settings, null); Text("  Configurar serviços")
            }
        }
        item { InfoCard(Icons.Default.Info, "Verificação SSH", "A conexão TCP confirma que há algo escutando no host e porta configurados. Ela não verifica usuário, senha ou autenticação SSH.") }
        item { InfoCard(Icons.Default.Build, "Termux Agent", "O app detecta se o pacote Termux está instalado. Para monitorar processos, é necessário instalar e configurar um agente local separado; sem ele, o estado permanece Não configurado.") }
    }
    if (configuring) ServiceConfigDialog(initial, onDismiss = { configuring = false }, onSave = { onSave(it); configuring = false })
    selected?.let { item -> AlertDialog(onDismissRequest = { selected = null }, title = { Text(item.displayName) }, text = { Text("Estado: ${statusLabel(item.status)}\nOrigem: ${item.detail ?: "Não informada"}\nEndereço: ${item.address.ifBlank { "Indisponível" }}\nÚltima verificação: ${dateTime(item.checkedAt)}") }, confirmButton = { TextButton(onClick = { selected = null }) { Text("Fechar") } }) }
}

@Composable
private fun ServiceDetailCard(check: ServiceCheckEntity, shownOnHome: Boolean, onShownOnHomeChange: (Boolean) -> Unit, onClick: () -> Unit) {
    val title = check.displayName
    val status = check.status
    Card(shape = RoundedCornerShape(20.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(painterResource(R.drawable.services_icon), null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(24.dp))
                Text(title, Modifier.weight(1f).padding(start = 10.dp), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                StatusChip(status)
            }
            Text(check.address.ifBlank { "Endereço/porta indisponível" }, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(check.detail ?: "Origem não informada", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("Verificado ${dateTime(check.checkedAt)}${check.responseMillis?.let { ms -> " · ${ms} ms" } ?: ""}", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Mostrar na tela inicial", Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                Switch(checked = shownOnHome, onCheckedChange = onShownOnHomeChange)
            }
            TextButton(onClick = onClick) { Text("Detalhes") }
        }
    }
}

@Composable
private fun StatusChip(status: String) {
    val color = when (status) { "ONLINE" -> MaterialTheme.colorScheme.primary; "OFFLINE" -> MaterialTheme.colorScheme.error; "DEGRADED" -> Color(0xFFFFC857); else -> MaterialTheme.colorScheme.onSurfaceVariant }
    Surface(shape = CircleShape, color = color.copy(alpha = .14f)) { Text(statusLabel(status), Modifier.padding(horizontal = 10.dp, vertical = 5.dp), style = MaterialTheme.typography.labelSmall, color = color, fontWeight = FontWeight.SemiBold) }
}

@Composable
private fun ServiceConfigDialog(initial: ServiceConfiguration, onDismiss: () -> Unit, onSave: (ServiceConfiguration) -> Unit) {
    var n8nHost by remember { mutableStateOf(initial.n8nHost) }
    var n8nPort by remember { mutableStateOf(initial.n8nPort.toString()) }
    var n8nPath by remember { mutableStateOf(initial.n8nPath) }
    var n8nHttps by remember { mutableStateOf(initial.n8nHttps) }
    var n8nEnabled by remember { mutableStateOf(initial.n8nEnabled) }
    var sshHost by remember { mutableStateOf(initial.sshHost) }
    var sshPort by remember { mutableStateOf(initial.sshPort.toString()) }
    var sshEnabled by remember { mutableStateOf(initial.sshEnabled) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Configurar serviços") },
        text = {
            Column(Modifier.heightIn(max = 560.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) { Text("n8n", Modifier.weight(1f), fontWeight = FontWeight.SemiBold); Switch(n8nEnabled, { n8nEnabled = it }) }
                OutlinedTextField(n8nHost, { n8nHost = it.take(253) }, label = { Text("Servidor n8n (IP ou domínio)") }, placeholder = { Text("192.168.1.20") }, singleLine = true)
                OutlinedTextField(n8nPort, { n8nPort = it.filter(Char::isDigit).take(5) }, label = { Text("Porta") }, singleLine = true)
                OutlinedTextField(n8nPath, { n8nPath = it.take(120) }, label = { Text("Caminho de saúde") }, singleLine = true)
                Row(verticalAlignment = Alignment.CenterVertically) { Text("Usar HTTPS", Modifier.weight(1f)); Switch(n8nHttps, { n8nHttps = it }) }
                HorizontalDivider()
                Row(verticalAlignment = Alignment.CenterVertically) { Text("SSH", Modifier.weight(1f), fontWeight = FontWeight.SemiBold); Switch(sshEnabled, { sshEnabled = it }) }
                OutlinedTextField(sshHost, { sshHost = it.take(253) }, label = { Text("Servidor SSH (IP ou domínio)") }, placeholder = { Text("192.168.1.20") }, singleLine = true)
                OutlinedTextField(sshPort, { sshPort = it.filter(Char::isDigit).take(5) }, label = { Text("Porta SSH") }, singleLine = true)
                Text("localhost aponta para este mesmo celular. Para verificar serviços em outro dispositivo, informe o IP ou domínio dele.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        },
        confirmButton = {
            TextButton(onClick = {
                onSave(ServiceConfiguration(n8nEnabled, n8nHost.trim(), n8nPort.toIntOrNull()?.coerceIn(1, 65535) ?: 5680, n8nPath, n8nHttps, sshEnabled, sshHost.trim(), sshPort.toIntOrNull()?.coerceIn(1, 65535) ?: 8022))
            }) { Text("Salvar") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
    )
}

@Composable
private fun HistoryScreen(history: List<MetricSnapshotEntity>) {
    var selected by remember { mutableStateOf(HistoryMetric.RAM) }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { Text("Histórico", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold); Text("Últimas 24 horas · ${history.size} leituras", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            var expanded by remember { mutableStateOf(false) }
            Box {
                OutlinedButton(onClick = { expanded = true }, contentPadding = PaddingValues(horizontal = 10.dp)) { Text(selected.label); Icon(Icons.Default.ArrowDropDown, null) }
                DropdownMenu(expanded, { expanded = false }) { HistoryMetric.entries.forEach { metric -> DropdownMenuItem(text = { Text(metric.label) }, onClick = { selected = metric; expanded = false }) } }
            }
        }
        }
        item { HistoryMetricCard(selected, history, tall = true) }
        HistoryMetric.entries.filter { it != selected }.forEach { metric -> item(key = "history_${metric.name}") { HistoryMetricCard(metric, history, tall = false) } }
        if (history.isEmpty()) item { InfoCard(Icons.Default.DateRange, "Sem amostras", "Inicie o monitoramento para gravar leituras reais neste dispositivo.") }
        item { Spacer(Modifier.height(8.dp)) }
    }
}

private enum class HistoryMetric(val label: String, val value: (MetricSnapshotEntity) -> Float?) {
    RAM("Uso de RAM", { it.memoryPercent() }),
    CPU("Uso de CPU", { it.cpuUsagePercent }),
    STORAGE("Armazenamento", { it.storagePercent() }),
    TEMPERATURE("Temperatura", { it.batteryTemperatureC }),
    BATTERY("Bateria", { it.batteryPercent?.toFloat() }),
}

@Composable
private fun HistoryMetricCard(metric: HistoryMetric, history: List<MetricSnapshotEntity>, tall: Boolean) {
    val points = history.mapNotNull { metric.value(it) }
    Card(shape = RoundedCornerShape(19.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(metric.label, Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                Text(if (points.isEmpty()) "Indisponível" else "Agora ${metric.format(points.last())}", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
            }
            if (points.isEmpty()) Text("Sem dados reais neste período", Modifier.padding(top = 14.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            else {
                Text("Mín ${metric.format(points.minOrNull()!!)}   Máx ${metric.format(points.maxOrNull()!!)}   Média ${metric.format(points.average().toFloat())}", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                HistoryChart(points, Modifier.fillMaxWidth().height(if (tall) 156.dp else 82.dp))
            }
        }
    }
}

@Composable
private fun CompactHistoryCard(history: List<MetricSnapshotEntity>) {
    var selected by remember { mutableStateOf(HistoryMetric.RAM) }
    val points = history.mapNotNull { selected.value(it) }
    Card(shape = RoundedCornerShape(20.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (points.isEmpty()) "${selected.label}: indisponível" else "${selected.label}: ${selected.format(points.last())}", Modifier.weight(1f), style = MaterialTheme.typography.labelLarge)
                var expanded by remember { mutableStateOf(false) }
                Box {
                    IconButton(onClick = { expanded = true }) { Icon(Icons.Default.ArrowDropDown, "Selecionar métrica") }
                    DropdownMenu(expanded, { expanded = false }) { HistoryMetric.entries.forEach { metric -> DropdownMenuItem(text = { Text(metric.label) }, onClick = { selected = metric; expanded = false }) } }
                }
            }
            if (points.isEmpty()) Text("O gráfico será preenchido com amostras reais.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            else HistoryChart(points, Modifier.fillMaxWidth().height(112.dp))
        }
    }
}

@Composable
private fun HistoryChart(points: List<Float>, modifier: Modifier = Modifier) {
    val line = MaterialTheme.colorScheme.primary
    val grid = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = .16f)
    val fill = Brush.verticalGradient(listOf(line.copy(alpha = .36f), line.copy(alpha = .015f)))
    Canvas(modifier.padding(top = 8.dp)) {
        val chart = points.takeLast(120)
        if (chart.isEmpty()) return@Canvas
        val min = minOf(0f, chart.minOrNull() ?: 0f)
        val max = maxOf(if (points.firstOrNull()?.let { it in 0f..100f } == true) 100f else 0f, chart.maxOrNull() ?: 1f)
        val range = (max - min).takeIf { it > 0f } ?: 1f
        repeat(4) { index ->
            val y = size.height * index / 3f
            drawLine(grid, androidx.compose.ui.geometry.Offset(0f, y), androidx.compose.ui.geometry.Offset(size.width, y), 1.dp.toPx())
        }
        val coordinates = chart.mapIndexed { index, value ->
            androidx.compose.ui.geometry.Offset(size.width * index / maxOf(chart.lastIndex, 1), size.height - (value - min) / range * size.height)
        }
        val path = androidx.compose.ui.graphics.Path().apply {
            moveTo(coordinates.first().x, coordinates.first().y)
            coordinates.drop(1).forEach { lineTo(it.x, it.y) }
        }
        if (coordinates.size > 1) {
            val shaded = androidx.compose.ui.graphics.Path().apply {
                addPath(path); lineTo(coordinates.last().x, size.height); lineTo(coordinates.first().x, size.height); close()
            }
            drawPath(shaded, fill)
            drawPath(path, line, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round))
        } else drawCircle(line, 4.dp.toPx(), coordinates.first())
    }
}

@Composable
private fun AlertsScreen(active: List<AlertEventEntity>, recent: List<AlertEventEntity>, preferences: CloudPreferences, onSave: () -> Unit, onRequestNotifications: () -> Unit) {
    var memory by remember { mutableIntStateOf(preferences.thresholds().memoryPercent) }
    var storage by remember { mutableIntStateOf(preferences.thresholds().storagePercent) }
    var temperature by remember { mutableIntStateOf(preferences.thresholds().batteryTemperatureC.toInt()) }
    val context = androidx.compose.ui.platform.LocalContext.current
    val notificationsAllowed = Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
            Row(Modifier.fillMaxWidth().padding(15.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(if (notificationsAllowed) Icons.Default.Notifications else Icons.Default.Notifications, null, tint = MaterialTheme.colorScheme.primary)
                Column(Modifier.weight(1f).padding(start = 12.dp)) { Text("Notificações", fontWeight = FontWeight.SemiBold); Text(if (notificationsAllowed) "Permissão concedida" else "Permissão desativada", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                if (!notificationsAllowed) TextButton(onClick = onRequestNotifications) { Text("Ativar") }
            }
        } }
        item { Text("Limites de monitoramento", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
        item { ThresholdControl("Uso de memória", memory, "%", 50..98) { memory = it } }
        item { ThresholdControl("Armazenamento usado", storage, "%", 50..99) { storage = it } }
        item { ThresholdControl("Temperatura da bateria", temperature, " °C", 30..60) { temperature = it } }
        item { Button(onClick = { preferences.saveThresholds(AlertThresholds(memory, storage, preferences.thresholds().batteryPercent, temperature.toFloat())); onSave() }, modifier = Modifier.fillMaxWidth()) { Text("Salvar limites") } }
        item { Text("Alertas ativos (${active.size})", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
        if (active.isEmpty()) item { EmptyState(Icons.Default.CheckCircle, "Nenhum alerta ativo", "As métricas disponíveis estão dentro dos limites configurados.") }
        items(active, key = { "active_${it.id}" }) { AlertCard(it, active = true) }
        item { Text("Histórico recente", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
        if (recent.isEmpty()) item { Text("Os alertas detectados aparecerão aqui.", color = MaterialTheme.colorScheme.onSurfaceVariant) }
        items(recent, key = { "recent_${it.id}" }) { AlertCard(it, active = it.isActive) }
        item { Spacer(Modifier.height(8.dp)) }
    }
}

@Composable
private fun AlertCard(alert: AlertEventEntity, active: Boolean) {
    val color = if (active) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary
    Card(shape = RoundedCornerShape(17.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(if (active) Icons.Default.Warning else Icons.Default.DateRange, null, tint = color)
            Column(Modifier.weight(1f).padding(start = 10.dp)) {
                Text(alert.title, fontWeight = FontWeight.SemiBold)
                Text(alert.detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(dateTime(alert.createdAt), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun SettingsScreen(preferences: CloudPreferences, monitoring: Boolean, dashboardLayout: DashboardLayout, onLayoutChange: (DashboardLayout) -> Unit, onDiscover: () -> Unit, onMonitoring: (Boolean) -> Unit, onNavigate: (CloudPage) -> Unit, onSave: () -> Unit, onConnect: () -> Unit, connectionStatus: String, deviceName: String?) {
    var interval by remember { mutableIntStateOf(preferences.sampleIntervalSeconds) }
    var retention by remember { mutableIntStateOf(preferences.historyRetentionDays) }
    var showAbout by remember { mutableStateOf(false) }
    var host by remember { mutableStateOf(preferences.j4Host) }
    var port by remember { mutableStateOf(preferences.j4Port.toString()) }
    var timeout by remember { mutableStateOf(preferences.j4TimeoutMillis.toString()) }
    var apiKey by remember { mutableStateOf(preferences.j4Key) }
    LaunchedEffect(preferences.j4Host, preferences.j4Port) { host = preferences.j4Host; port = preferences.j4Port.toString() }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Dispositivo monitorado · J4", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        Text("Estado: ${connectionStatusLabel(connectionStatus)}${deviceName?.let { " · $it" } ?: ""}", color = if (connectionStatus == "CONNECTED") MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedTextField(host, { host = it.take(253) }, label = { Text("IP ou nome do J4") }, placeholder = { Text("192.168.1.20") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(port, { port = it.filter(Char::isDigit).take(5) }, label = { Text("Porta da API") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(timeout, { timeout = it.filter(Char::isDigit).take(5) }, label = { Text("Timeout · milissegundos") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(apiKey, { apiKey = it.filter { c -> c.isDigit() || c.lowercaseChar() in 'a'..'f' }.take(64) }, label = { Text("Chave de pareamento (64 hex)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedButton(onClick = onDiscover, modifier = Modifier.fillMaxWidth()) { Icon(painterResource(R.drawable.refresh_icon), null); Text("  Descobrir agente na rede") }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { preferences.j4Host = host; preferences.j4Port = port.toIntOrNull() ?: 8787; preferences.j4TimeoutMillis = timeout.toIntOrNull() ?: 5000; preferences.j4Key = apiKey; onConnect() }, modifier = Modifier.weight(1f)) { Text("Salvar e testar") }
            OutlinedButton(onClick = { preferences.trustedDeviceId = ""; preferences.j4Key = ""; apiKey = ""; onConnect() }) { Text("Desvincular") }
        }
        Text("A chave fica cifrada no Android Keystore. Os dados do POCO não preenchem o dashboard do J4.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        DashboardLayoutEditor(dashboardLayout, onLayoutChange)
        Card(shape = RoundedCornerShape(19.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
            Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Default.FavoriteBorder, null, tint = MaterialTheme.colorScheme.primary)
                Column(Modifier.weight(1f).padding(horizontal = 12.dp)) { Text("Monitoramento contínuo", fontWeight = FontWeight.SemiBold); Text(if (monitoring) "Ativo · consulta J4 e registra diagnóstico local" else "Pausado · J4 atualiza ao consultar", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Switch(monitoring, onMonitoring)
            }
        }
        ThresholdControl("Intervalo de coleta", interval, " s", 30..300) { interval = it }
        ThresholdControl("Retenção do histórico", retention, " dias", 1..90) { retention = it }
        Button(onClick = { preferences.sampleIntervalSeconds = interval; preferences.historyRetentionDays = retention; onSave() }, modifier = Modifier.fillMaxWidth()) { Text("Salvar ajustes") }
        SettingsLink(Icons.AutoMirrored.Filled.List, "Serviços", "Endereços, portas e verificações", { onNavigate(CloudPage.SERVICES) })
        SettingsLink(Icons.Default.Notifications, "Alertas", "Limites e permissões de notificação", { onNavigate(CloudPage.ALERTS) })
        SettingsLink(Icons.Default.Info, "Sobre", "Luiggi Cloud · versão 1.2 · Android 9+ · ARMv7/ARM64", { showAbout = true })
        InfoCard(Icons.Default.Phone, "Execução em segundo plano", "Com monitoramento contínuo ativo, o serviço consulta o J4 na cadência escolhida. WorkManager faz recuperação periódica (mínimo de 15 min); Android e otimizações de bateria podem atrasar ou interromper as consultas.")
        InfoCard(Icons.Default.Lock, "Privacidade e rede", "Métricas e histórico ficam no dispositivo. HTTP é permitido para os hosts configurados; prefira HTTPS fora da rede local. O verificador não oferece configuração de credenciais.")
    }
    if (showAbout) AlertDialog(
        onDismissRequest = { showAbout = false },
        icon = { Icon(Icons.AutoMirrored.Filled.List, null, tint = MaterialTheme.colorScheme.primary) },
        title = { Text("Luiggi Cloud 1.1") },
        text = { Text("Monitoramento local com dados fornecidos pelo Android. Package com.luiggi.cloud · API mínima 28 · ARMv7 e ARM64.") },
        confirmButton = { TextButton(onClick = { showAbout = false }) { Text("Fechar") } },
    )
}

@Composable
private fun DashboardLayoutEditor(layout: DashboardLayout, onChange: (DashboardLayout) -> Unit) {
    val metricLabels = mapOf("ram" to "RAM", "storage" to "Armazenamento", "cpu" to "CPU", "temperature" to "Temperatura", "battery" to "Bateria", "wifi" to "Wi-Fi", "ip" to "Endereço IP", "uptime" to "Tempo ligado")
    val sectionLabels = mapOf("general" to "Estado geral", "metrics" to "Cartões de métricas", "services" to "Serviços", "history" to "Gráfico · últimas 24 h", "connectivity" to "Resumo de conectividade", "device" to "Informações do dispositivo")
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Personalizar tela inicial", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        Text("A ordem e visibilidade são salvas neste aparelho. O estado de conexão permanece sempre visível.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text("Métricas", style = MaterialTheme.typography.titleMedium)
        layout.metricOrder.forEachIndexed { index, id ->
            LayoutOptionRow(metricLabels[id] ?: id, "Cartão ${index + 1}", id in layout.visibleMetrics,
                moveUp = { if (index > 0) onChange(layout.copy(metricOrder = layout.metricOrder.toMutableList().apply { add(index - 1, removeAt(index)) })) },
                moveDown = { if (index < layout.metricOrder.lastIndex) onChange(layout.copy(metricOrder = layout.metricOrder.toMutableList().apply { add(index + 1, removeAt(index)) })) },
                onVisible = { visible -> onChange(layout.copy(visibleMetrics = if (visible) layout.visibleMetrics + id else layout.visibleMetrics - id)) })
        }
        Text("Seções", style = MaterialTheme.typography.titleMedium)
        layout.sectionOrder.forEachIndexed { index, id ->
            LayoutOptionRow(sectionLabels[id] ?: id, "Seção ${index + 1}", id in layout.visibleSections,
                moveUp = { if (index > 0) onChange(layout.copy(sectionOrder = layout.sectionOrder.toMutableList().apply { add(index - 1, removeAt(index)) })) },
                moveDown = { if (index < layout.sectionOrder.lastIndex) onChange(layout.copy(sectionOrder = layout.sectionOrder.toMutableList().apply { add(index + 1, removeAt(index)) })) },
                onVisible = { visible -> onChange(layout.copy(visibleSections = if (visible) layout.visibleSections + id else layout.visibleSections - id)) })
        }
        OutlinedButton(onClick = { onChange(DashboardLayout()) }, modifier = Modifier.fillMaxWidth()) { Text("Restaurar configuração padrão") }
    }
}

@Composable
private fun LayoutOptionRow(title: String, position: String, visible: Boolean, moveUp: () -> Unit, moveDown: () -> Unit, onVisible: (Boolean) -> Unit) {
    Card(shape = RoundedCornerShape(15.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { Text(title, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium); Text(position, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            IconButton(onClick = moveUp) { Icon(Icons.Default.KeyboardArrowUp, "Mover para cima") }
            IconButton(onClick = moveDown) { Icon(Icons.Default.KeyboardArrowDown, "Mover para baixo") }
            Switch(checked = visible, onCheckedChange = onVisible)
        }
    }
}

private fun connectionStatusLabel(status: String) = when(status) { "CONNECTED" -> "J4 conectado"; "CONNECTING" -> "Conectando"; "AUTH_ERROR" -> "Falha de autenticação"; "TIMEOUT" -> "Tempo esgotado"; "STALE" -> "Dados desatualizados"; "IDENTITY_MISMATCH" -> "Host diferente do vinculado"; "NOT_CONFIGURED" -> "J4 não configurado"; else -> "Desconectado" }

private fun JSONObject.optNullableLong(name: String): Long? = if (!has(name) || isNull(name)) null else optLong(name)
private fun JSONObject.optNullableDouble(name: String): Double? = if (!has(name) || isNull(name)) null else optDouble(name)
private fun JSONObject.optNullableBoolean(name: String): Boolean? = if (!has(name) || isNull(name)) null else optBoolean(name)

@Composable
private fun SettingsLink(icon: ImageVector, title: String, detail: String, onClick: () -> Unit = {}) {
    Card(onClick = onClick, shape = RoundedCornerShape(17.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Row(Modifier.fillMaxWidth().padding(15.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
            Column(Modifier.weight(1f).padding(start = 12.dp)) { Text(title, fontWeight = FontWeight.SemiBold); Text(detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun ThresholdControl(title: String, value: Int, unit: String, range: IntRange, onChange: (Int) -> Unit) {
    Card(shape = RoundedCornerShape(17.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 15.dp, vertical = 9.dp)) {
            Text("$title · $value$unit", style = MaterialTheme.typography.labelLarge)
            Slider(value.toFloat(), { onChange(it.toInt()) }, valueRange = range.first.toFloat()..range.last.toFloat(), steps = (range.last - range.first - 1).coerceAtLeast(0))
        }
    }
}

@Composable
private fun EmptyState(icon: ImageVector, title: String, description: String) {
    Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
            Column(Modifier.padding(start = 12.dp)) { Text(title, fontWeight = FontWeight.SemiBold); Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}

@Composable
private fun InfoCard(icon: ImageVector, title: String, text: String) {
    Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(15.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) { Icon(icon, null, tint = MaterialTheme.colorScheme.primary); Text(title, Modifier.padding(start = 9.dp), fontWeight = FontWeight.SemiBold) }
            Text(text, Modifier.padding(top = 8.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

private fun serviceSummary(checks: Map<String, ServiceCheckEntity>): String {
    val configured = checks.values.filter { it.serviceKey != "termux-agent" && it.status != "NOT_CONFIGURED" }
    return if (configured.isEmpty()) "Nenhum verificado" else "${configured.count { it.status == "ONLINE" }}/${configured.size} online"
}

private fun statusLabel(status: String): String = when (status) {
    "ONLINE" -> "Online"
    "OFFLINE" -> "Offline"
    "CONNECTION_ERROR" -> "Erro de conexão"
    "DEGRADED" -> "Resposta inesperada"
    "NOT_INSTALLED" -> "Não instalado"
    "NOT_CONFIGURED" -> "Não configurado"
    else -> status
}

private fun MetricSnapshotEntity.memoryUsedBytesOrNull() = if (memoryTotalBytes != null && memoryAvailableBytes != null) (memoryTotalBytes - memoryAvailableBytes).coerceAtLeast(0) else null
private fun MetricSnapshotEntity.storageUsedBytesOrNull() = if (storageTotalBytes != null && storageAvailableBytes != null) (storageTotalBytes - storageAvailableBytes).coerceAtLeast(0) else null
private fun MetricSnapshotEntity.memoryPercent() = percent(memoryUsedBytesOrNull(), memoryTotalBytes)
private fun MetricSnapshotEntity.storagePercent() = percent(storageUsedBytesOrNull(), storageTotalBytes)
private fun HistoryMetric.format(value: Float) = if (this == HistoryMetric.TEMPERATURE) "${oneDecimal(value)} °C" else "${value.toInt()}%"
private fun dateTime(time: Long) = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(time))
private fun duration(seconds: Long): String = "${seconds / 3600} h ${(seconds % 3600) / 60} min"
private fun bytes(bytes: Long?): String = bytes?.let { "%.1f GB".format(Locale.getDefault(), it / 1_073_741_824.0) } ?: "Indisponível"
private fun oneDecimal(value: Float) = "%.1f".format(Locale.getDefault(), value)
private fun pct(used: Long?, total: Long?) = percent(used, total)?.let { "${it.toInt()}%" }
private fun percent(used: Long?, total: Long?): Float? = if (used == null || total == null || total <= 0L) null else (used.toDouble() * 100.0 / total).toFloat().coerceIn(0f, 100f)

private const val DAY_MS = 24L * 60L * 60L * 1000L
