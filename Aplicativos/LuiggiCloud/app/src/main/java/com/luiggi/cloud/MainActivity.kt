package com.luiggi.cloud

import android.os.Bundle
import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.setContent
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.luiggi.cloud.data.CloudPreferences
import com.luiggi.cloud.data.MonitoringRepository
import com.luiggi.cloud.data.database.AlertEventEntity
import com.luiggi.cloud.data.database.MetricSnapshotEntity
import com.luiggi.cloud.data.database.ServiceCheckEntity
import com.luiggi.cloud.services.MonitoringService
import com.luiggi.cloud.ui.theme.LuiggiCloudTheme
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.util.Date

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { LuiggiCloudTheme { CloudApp() } }
    }
}

private enum class Page(val title: String, val mark: String) {
    HOME("Início", "⌂"), SERVICES("Serviços", "◇"), HISTORY("Histórico", "▥"), ALERTS("Alertas", "!"), SETTINGS("Ajustes", "⚙")
}

@Composable
private fun CloudApp() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val repository = remember { MonitoringRepository(context) }
    val prefs = remember { CloudPreferences(context) }
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf(Page.HOME) }
    var latest by remember { mutableStateOf<MetricSnapshotEntity?>(null) }
    var history by remember { mutableStateOf<List<MetricSnapshotEntity>>(emptyList()) }
    var activeAlerts by remember { mutableStateOf<List<AlertEventEntity>>(emptyList()) }
    var recentAlerts by remember { mutableStateOf<List<AlertEventEntity>>(emptyList()) }
    var serviceChecks by remember { mutableStateOf<List<ServiceCheckEntity>>(emptyList()) }
    var monitoringEnabled by remember { mutableStateOf(prefs.monitoringEnabled) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var pendingMonitoringStart by remember { mutableStateOf(false) }
    val notificationPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (pendingMonitoringStart && granted) runCatching { MonitoringService.start(context); monitoringEnabled = true }
            .onFailure { message = "Não foi possível iniciar o monitoramento" }
        else if (pendingMonitoringStart) message = "Permita notificações para acompanhar o monitoramento contínuo"
        pendingMonitoringStart = false
    }
    fun setMonitoring(enabled: Boolean) {
        if (!enabled) {
            runCatching { MonitoringService.stop(context); monitoringEnabled = false }
                .onFailure { message = "Não foi possível parar o monitoramento" }
        } else if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            pendingMonitoringStart = true
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            runCatching { MonitoringService.start(context); monitoringEnabled = true }
                .onFailure { message = "O Android não permitiu iniciar o monitoramento. Verifique as notificações e a bateria." }
        }
    }
    LaunchedEffect(Unit) {
        launch { repository.latestSnapshot.collect { latest = it } }
        launch { repository.historySince(System.currentTimeMillis() - 24 * 60 * 60 * 1000L).collect { history = it } }
        launch { repository.activeAlerts.collect { activeAlerts = it } }
        launch { repository.recentAlerts.collect { recentAlerts = it } }
        launch { repository.latestServiceCheck("n8n").collect { item -> serviceChecks = listOfNotNull(item) + serviceChecks.filter { it.serviceKey != "n8n" } } }
        launch { repository.latestServiceCheck("ssh").collect { item -> serviceChecks = serviceChecks.filter { it.serviceKey != "ssh" } + listOfNotNull(item) } }
        launch { repository.latestServiceCheck("termux").collect { item -> serviceChecks = serviceChecks.filter { it.serviceKey != "termux" } + listOfNotNull(item) } }
    }
    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = {
            NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                Page.entries.forEach { item ->
                    NavigationBarItem(selected = page == item, onClick = { page = item }, icon = { Text(item.mark) }, label = { Text(item.title) })
                }
            }
        },
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("LUIGGI CLOUD", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold)
                    Text(page.title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
                }
                if (busy) CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
                else TextButton(onClick = {
                    scope.launch { busy = true; runCatching { repository.sampleAndStore(); message = "Leitura atualizada" }.onFailure { message = "Não foi possível atualizar: ${it.localizedMessage ?: "erro"}" }; busy = false }
                }) { Text("Atualizar") }
            }
            when (page) {
                Page.HOME -> HomeScreen(latest, serviceChecks, monitoringEnabled, onToggle = ::setMonitoring)
                Page.SERVICES -> ServicesScreen(serviceChecks, onRefresh = { scope.launch { busy = true; runCatching { repository.checkServices() }.onFailure { message = it.localizedMessage }; busy = false } }, onSave = { cfg -> prefs.saveServiceConfiguration(cfg); message = "Configuração salva" })
                Page.HISTORY -> HistoryScreen(history)
                Page.ALERTS -> AlertsScreen(activeAlerts, recentAlerts, prefs, onSave = { message = "Limites salvos" })
                Page.SETTINGS -> SettingsScreen(prefs, monitoringEnabled, onToggle = ::setMonitoring, onSave = { message = "Preferências salvas" })
            }
        }
        message?.let { msg -> LaunchedEffect(msg) { kotlinx.coroutines.delay(2500); message = null } }
    }
}

@Composable
private fun HomeScreen(snapshot: MetricSnapshotEntity?, checks: List<ServiceCheckEntity>, monitoring: Boolean, onToggle: (Boolean) -> Unit) {
    LazyColumn(contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
                Column(Modifier.fillMaxWidth().padding(18.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) { Text("Monitoramento", style = MaterialTheme.typography.titleMedium); Text(if (monitoring) "Coleta contínua ativada" else "Toque para iniciar a coleta", color = MaterialTheme.colorScheme.onSurfaceVariant) }
                        Switch(monitoring, onToggle)
                    }
                    if (snapshot != null) Text("Última leitura · ${dateTime(snapshot.capturedAt)}", Modifier.padding(top = 8.dp), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        item { Text("Dispositivo", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    MetricCard("Memória", snapshot?.let { it.memoryTotalBytes?.let { _ -> pct(it.memoryTotalBytes?.minus(it.memoryAvailableBytes ?: 0), it.memoryTotalBytes) } } ?: "Indisponível", snapshot?.let { bytes(it.memoryAvailableBytes) + " disponível" } ?: "Sem leitura", Modifier.weight(1f))
                    MetricCard("Armazenamento", snapshot?.let { pct(it.storageTotalBytes?.minus(it.storageAvailableBytes ?: 0), it.storageTotalBytes) } ?: "Indisponível", snapshot?.let { bytes(it.storageAvailableBytes) + " livre" } ?: "Sem leitura", Modifier.weight(1f))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    MetricCard("CPU", snapshot?.cpuUsagePercent?.let { "${it.toInt()}%" } ?: "Indisponível", snapshot?.systemLoad1m?.let { "Carga ${"%.2f".format(it)}" } ?: "Sem leitura", Modifier.weight(1f))
                    MetricCard("Bateria", snapshot?.batteryPercent?.let { "$it%" } ?: "Indisponível", snapshot?.batteryTemperatureC?.let { "${"%.1f".format(it)} °C" } ?: (snapshot?.isCharging?.let { if (it) "Carregando" else "" } ?: "Sem leitura"), Modifier.weight(1f))
                }
            }
        }
        item { Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) { Column(Modifier.fillMaxWidth().padding(16.dp)) {
            Text("Conectividade", style = MaterialTheme.typography.titleMedium)
            Text("Rede: ${snapshot?.networkType ?: "Indisponível"}", Modifier.padding(top = 8.dp))
            Text("IP local: ${snapshot?.localIpAddress ?: "Indisponível"}", color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("Internet: ${snapshot?.internetValidated?.let { if (it) "Validada" else "Sem acesso" } ?: "Indisponível"}", color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("Tempo ligado: ${snapshot?.let { duration(it.uptimeSeconds) } ?: "Indisponível"}", color = MaterialTheme.colorScheme.onSurfaceVariant)
        } } }
        item { Text("Serviços", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold) }
        items(listOf("n8n", "ssh", "termux")) { key ->
            val check = checks.firstOrNull { it.serviceKey == key }
            StatusRow(check?.displayName ?: when(key) { "n8n" -> "n8n local"; "ssh" -> "SSH / Termux"; else -> "Termux" }, check?.status?.prettyStatus() ?: "Sem verificação", check?.checkedAt?.let(::dateTime))
        }
        item { Text("As métricas dependem do que o Android e o fabricante disponibilizam. Campos inacessíveis aparecem como indisponíveis.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(bottom = 12.dp)) }
    }
}

@Composable
private fun MetricCard(title: String, value: String, detail: String, modifier: Modifier = Modifier) {
    Card(modifier, colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(16.dp)) {
            Text(title, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(value, Modifier.padding(top = 8.dp), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.primary)
            Text(detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun StatusRow(name: String, status: String, checked: String?) {
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { Text(name, fontWeight = FontWeight.Medium); Text(checked?.let { "$status · $it" } ?: status, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall) }
            Text("●", color = if (status == "Online") MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun ServicesScreen(checks: List<ServiceCheckEntity>, onRefresh: () -> Unit, onSave: (com.luiggi.cloud.data.ServiceConfiguration) -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { CloudPreferences(context) }
    var n8nPort by remember { mutableStateOf(prefs.serviceConfiguration().n8nPort.toString()) }
    var n8nPath by remember { mutableStateOf(prefs.serviceConfiguration().n8nPath) }
    var sshPort by remember { mutableStateOf(prefs.serviceConfiguration().sshPort.toString()) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        listOf("n8n", "ssh", "termux").forEach { key ->
            val item = checks.firstOrNull { it.serviceKey == key }
            StatusRow(item?.displayName ?: key.uppercase(), item?.status?.prettyStatus() ?: if (key == "termux") "Não configurado" else "Sem verificação", item?.checkedAt?.let(::dateTime))
            item?.detail?.let { Text(it, Modifier.padding(start = 8.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
        Text("n8n local", style = MaterialTheme.typography.titleMedium)
        OutlinedTextField(n8nPort, { n8nPort = it.filter(Char::isDigit).take(5) }, label = { Text("Porta localhost") }, singleLine = true)
        OutlinedTextField(n8nPath, { n8nPath = it.take(120) }, label = { Text("Caminho de saúde") }, singleLine = true)
        Text("SSH verifica somente se a porta TCP local responde. Isso não confirma autenticação nem funcionamento do daemon.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        OutlinedTextField(sshPort, { sshPort = it.filter(Char::isDigit).take(5) }, label = { Text("Porta SSH localhost") }, singleLine = true)
        Text("Termux aparece como instalado ou não instalado; o Android não expõe os processos internos sem um agente próprio.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { onSave(com.luiggi.cloud.data.ServiceConfiguration(n8nEnabled = true, n8nPort = n8nPort.toIntOrNull()?.coerceIn(1,65535) ?: 5680, n8nPath = n8nPath, sshEnabled = true, sshPort = sshPort.toIntOrNull()?.coerceIn(1,65535) ?: 8022)) }) { Text("Salvar") }
            OutlinedButton(onClick = onRefresh) { Text("Verificar agora") }
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun HistoryScreen(history: List<MetricSnapshotEntity>) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Últimas 24 horas · ${history.size} amostras", color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (history.isEmpty()) Text("Ainda não há histórico. Inicie o monitoramento e o gráfico será preenchido com leituras reais.")
        val metrics = listOf<Pair<String, (MetricSnapshotEntity) -> Float?>>("CPU (%)" to { it.cpuUsagePercent }, "Memória (%)" to { percent(it.memoryTotalBytes?.minus(it.memoryAvailableBytes ?: 0), it.memoryTotalBytes) }, "Armazenamento (%)" to { percent(it.storageTotalBytes?.minus(it.storageAvailableBytes ?: 0), it.storageTotalBytes) }, "Bateria (%)" to { it.batteryPercent?.toFloat() }, "Temp. bateria (°C)" to { it.batteryTemperatureC })
        metrics.forEach { (name, select) ->
            val values = history.mapNotNull { select(it) }
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
                Column(Modifier.fillMaxWidth().padding(14.dp)) {
                    Text(name, fontWeight = FontWeight.Medium)
                    if (values.isEmpty()) Text("Indisponível nas amostras", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    else {
                        Text("Atual ${"%.1f".format(values.last())} · mín ${"%.1f".format(values.minOrNull())} · máx ${"%.1f".format(values.maxOrNull())}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        MetricChart(values)
                    }
                }
            }
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun MetricChart(values: List<Float>) {
    val lineColor = MaterialTheme.colorScheme.primary
    Canvas(Modifier.fillMaxWidth().height(76.dp).padding(top = 8.dp)) {
        if (values.isEmpty()) return@Canvas
        val min = values.minOrNull() ?: 0f
        val max = values.maxOrNull() ?: 100f
        val range = (max - min).takeIf { it > 0f } ?: 1f
        val points = values.takeLast(100).mapIndexed { index, value ->
            androidx.compose.ui.geometry.Offset(size.width * index / maxOf(values.takeLast(100).size - 1, 1), size.height - (value - min) / range * size.height)
        }
        points.zipWithNext().forEach { (a, b) -> drawLine(lineColor, a, b, strokeWidth = 3.dp.toPx(), cap = StrokeCap.Round) }
    }
}

@Composable
private fun AlertsScreen(active: List<AlertEventEntity>, recent: List<AlertEventEntity>, prefs: CloudPreferences, onSave: () -> Unit) {
    var memory by remember { mutableIntStateOf(prefs.thresholds().memoryPercent) }
    var storage by remember { mutableIntStateOf(prefs.thresholds().storagePercent) }
    var battery by remember { mutableIntStateOf(prefs.thresholds().batteryPercent) }
    var temperature by remember { mutableIntStateOf(prefs.thresholds().batteryTemperatureC.toInt()) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Limites para alertas locais", style = MaterialTheme.typography.titleMedium)
        ThresholdControl("Memória", memory, "%", 50..98) { memory = it }
        ThresholdControl("Armazenamento", storage, "%", 50..99) { storage = it }
        ThresholdControl("Bateria baixa", battery, "%", 5..50) { battery = it }
        ThresholdControl("Temperatura da bateria", temperature, "°C", 30..60) { temperature = it }
        Button(onClick = { prefs.saveThresholds(com.luiggi.cloud.data.AlertThresholds(memory, storage, battery, temperature.toFloat())); onSave() }) { Text("Salvar limites") }
        Text("Ativos (${active.size})", style = MaterialTheme.typography.titleMedium)
        if (active.isEmpty()) Text("Nenhum alerta ativo.", color = MaterialTheme.colorScheme.onSurfaceVariant)
        active.forEach { AlertCard(it) }
        Text("Recentes", style = MaterialTheme.typography.titleMedium)
        if (recent.isEmpty()) Text("Nenhum alerta registrado.", color = MaterialTheme.colorScheme.onSurfaceVariant)
        recent.forEach { AlertCard(it) }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun ThresholdControl(title: String, value: Int, unit: String, range: IntRange, onChange: (Int) -> Unit) {
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
            Text("$title · $value$unit")
            Slider(value.toFloat(), { onChange(it.toInt()) }, valueRange = range.first.toFloat()..range.last.toFloat(), steps = (range.last - range.first - 1).coerceAtLeast(0))
        }
    }
}

@Composable
private fun AlertCard(alert: AlertEventEntity) {
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
        Column(Modifier.fillMaxWidth().padding(14.dp)) {
            Text(alert.title, fontWeight = FontWeight.Medium)
            Text(alert.detail, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(dateTime(alert.createdAt), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun SettingsScreen(prefs: CloudPreferences, monitoring: Boolean, onToggle: (Boolean) -> Unit, onSave: () -> Unit) {
    var interval by remember { mutableIntStateOf(prefs.sampleIntervalSeconds) }
    var retention by remember { mutableIntStateOf(prefs.historyRetentionDays) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
            Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Text("Coleta em segundo plano", style = MaterialTheme.typography.titleMedium); Text(if (monitoring) "Ativa" else "Parada", color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Switch(monitoring, onToggle)
            }
        }
        ThresholdControl("Intervalo de coleta", interval, " s", 30..300) { interval = it }
        ThresholdControl("Retenção local", retention, " dias", 1..90) { retention = it }
        Button(onClick = { prefs.sampleIntervalSeconds = interval; prefs.historyRetentionDays = retention; onSave() }) { Text("Salvar ajustes") }
        Text("Android pode adiar tarefas periódicas; o modo contínuo usa uma notificação persistente. A coleta automática após reiniciar depende das restrições de segundo plano e do fabricante.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text("Monitoramento local do dispositivo. Sem root, Tailscale ou agente de rede externo.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private fun String.prettyStatus() = when (this) { "ONLINE" -> "Online"; "OFFLINE" -> "Offline"; "DEGRADED" -> "Resposta inesperada"; "NOT_INSTALLED" -> "Não instalado"; "NOT_CONFIGURED" -> "Não configurado"; "DISABLED" -> "Desativado"; else -> this }
private fun dateTime(time: Long) = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(time))
private fun duration(seconds: Long): String = "${seconds / 3600} h ${(seconds % 3600) / 60} min"
private fun bytes(bytes: Long?): String = bytes?.let { "%.1f GB".format(it / 1_073_741_824.0) } ?: "Indisponível"
private fun pct(used: Long?, total: Long?) = percent(used, total)?.let { "${it.toInt()}%" } ?: "Indisponível"
private fun percent(used: Long?, total: Long?): Float? = if (used == null || total == null || total <= 0L) null else (used.toDouble() * 100 / total).toFloat().coerceIn(0f, 100f)
