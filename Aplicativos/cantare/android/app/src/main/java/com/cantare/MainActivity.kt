package com.cantare

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.material3.Scaffold
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.List
import androidx.compose.material3.ListItem
import androidx.compose.material3.Column
import androidx.compose.material3.Row
import androidx.compose.material3.Box
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Divider
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.derivedStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Alignment.Horizontal
import androidx.compose.ui.Alignment.Vertical
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Color.Transparent
import androidx.compose.ui.graphics.Color.White
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.px
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.RepeatOnLifecycle
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class MainActivity : ComponentActivity() {
    private val viewModel: MainViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            CantareTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = androidx.compose.material3.MaterialTheme.colorScheme.background
                ) {
                    CantareScreen(viewModel = viewModel)
                }
            }
        }
    }
}

class MainViewModel : ViewModel() {
    private val _songs = mutableStateOf<MutableList<Song>>(mutableListOf())
    val songs: List<Song> = _songs

    fun addSong(song: Song) {
        _songs.value = _songs.value + song
    }

    fun deleteSong(id: String) {
        _songs.value = _songs.value.filter { it.id != id }
    }
}

data class Song(
    val id: String = java.util.UUID.randomUUID().toString(),
    val title: String,
    val artist: String? = null,
    val lyrics: String = "",
    val createdAt: Long = System.currentTimeMillis()
)

@Composable
fun CantareScreen(viewModel: MainViewModel) {
    val songs by viewModel.songs.collectAsStateWithLifecycle()
    val scaffoldState = rememberScaffoldState()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Cantare") },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = androidx.compose.material3.MaterialTheme.colorScheme.primaryContainer
                ),
                actions = {
                    IconButton(onClick = { /* TODO: abrir settings */ }) {
                        Icon(
                            imageVector = androidx.compose.material.icons.outlined.Settings,
                            contentDescription = "Configurações"
                        )
                    }
                }
            )
        }
    ) { padding ->
        Box(modifier = Modifier
            .fillMaxSize()
            .padding(padding)
        ) {
            if (songs.isEmpty()) {
                EmptyState(onAddSong = { scaffoldState.drawerState.open() })
            } else {
                SongListScreen(songs = songs, onDelete = viewModel::deleteSong)
            }
        }
    }
}

@Composable
fun EmptyState(onAddSong: () -> Unit) {
    androidx.compose.material3.Box(
        modifier = androidx.compose.ui.Modifier.fillMaxSize(),
        contentAlignment = androidx.compose.ui.Alignment.Center
    ) {
        androidx.compose.foundation.layout.Column(
            horizontalAlignment = androidx.compose.ui.Alignment.CenterHorizontally,
            verticalArrangement = androidx.compose.foundation.layout.Arrangement.Center
        ) {
            androidx.compose.material3.Icon(
                imageVector = androidx.compose.material.icons.outlined.LibraryMusic,
                contentDescription = null,
                modifier = androidx.compose.ui.Modifier.size(64.dp),
                tint = androidx.compose.material3.MaterialTheme.colorScheme.primary
            )
            androidx.compose.material3.Text(
                text = "Nenhuma música cadastrada",
                fontSize = 20.sp,
                color = androidx.compose.material3.MaterialTheme.colorScheme.onSurface,
                fontWeight = androidx.compose.ui.text.font.FontWeight.Medium
            )
            androidx.compose.material3.Text(
                text = "Toque no botão + para adicionar sua primeira música",
                fontSize = 14.sp,
                color = androidx.compose.material3.MaterialTheme.colorScheme.onSurfaceVariant
            )
            androidx.compose.material3.FilledButton(
                onClick = onAddSong,
                modifier = androidx.compose.ui.Modifier.padding(top = 16.dp)
            ) {
                androidx.compose.material3.Icon(
                    imageVector = androidx.compose.material.icons.outlined.Add,
                    contentDescription = null
                )
                androidx.compose.material3.Text("Adicionar Música")
            }
        }
    }
}

@Composable
fun SongListScreen(songs: List<Song>, onDelete: (String) -> Unit) {
    androidx.compose.foundation.lazy.LazyColumn(
        modifier = androidx.compose.ui.Modifier.fillMaxSize(),
        contentPadding = androidx.compose.ui.Modifier.padding(16.dp),
        verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)
    ) {
        androidx.compose.foundation.lazy.items(songs) { song ->
            SongItem(song = song, onDelete = { onDelete(song.id) })
        }
    }
}

@Composable
fun SongItem(song: Song, onDelete: () -> Unit) {
    Card(
        modifier = androidx.compose.ui.Modifier.fillMaxWidth(),
        elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
        shape = androidx.compose.material3.RoundedCornerShape(12.dp)
    ) {
        androidx.compose.foundation.layout.Column(
            modifier = androidx.compose.ui.Modifier
                .fillMaxWidth()
                .padding(16.dp)
        ) {
            androidx.compose.foundation.layout.Row(
                modifier = androidx.compose.ui.Modifier.fillMaxWidth(),
                horizontalArrangement = androidx.compose.foundation.layout.Arrangement.SpaceBetween
            ) {
                androidx.compose.foundation.layout.Column {
                    androidx.compose.material3.Text(
                        text = it.title,
                        style = androidx.compose.material3.MaterialTheme.typography.headlineSmall,
                        fontWeight = androidx.compose.ui.text.font.FontWeight.Bold
                    )
                    it.artist?.let { artist ->
                        androidx.compose.material3.Text(
                            text = artist,
                            style = androidx.compose.material3.MaterialTheme.typography.bodyMedium,
                            color = androidx.compose.material3.MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
                androidx.compose.material3.IconButton(onClick = { /* TODO: abrir música */ }) {
                    androidx.compose.material3.Icon(
                        imageVector = androidx.compose.material.icons.outlined.Visibility,
                        contentDescription = "Abrir música"
                    )
                }
                androidx.compose.material3.IconButton(onClick = { /* TODO: editar */ }) {
                    androidx.compose.material3.Icon(
                        imageVector = androidx.compose.material.icons.outlined.Edit,
                        contentDescription = "Editar"
                    )
                }
                androidx.compose.material3.IconButton(onClick = { /* TODO: confirmar exclusão */ }) {
                    androidx.compose.material3.Icon(
                        imageVector = androidx.compose.material.icons.outlined.Delete,
                        contentDescription = "Excluir",
                        tint = androidx.compose.material3.MaterialTheme.colorScheme.error
                    )
                }
            }
        }
    }
}