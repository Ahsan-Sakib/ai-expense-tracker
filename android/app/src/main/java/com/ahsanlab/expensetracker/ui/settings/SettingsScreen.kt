package com.ahsanlab.expensetracker.ui.settings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ahsanlab.expensetracker.BuildConfig
import com.ahsanlab.expensetracker.data.ConversationSession
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.data.Health
import com.ahsanlab.expensetracker.ui.LoadState
import com.ahsanlab.expensetracker.ui.load
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class SettingsViewModel @Inject constructor(
    private val repository: ExpenseRepository,
    private val session: ConversationSession,
) : ViewModel() {
    private val _health = MutableStateFlow(LoadState<Health>())
    val health = _health.asStateFlow()
    val conversationId = session.id

    fun checkConnection() {
        viewModelScope.launch { _health.load { repository.health() } }
    }

    fun newConversation() = session.startNew()
}

@Composable
fun SettingsScreen(viewModel: SettingsViewModel = hiltViewModel()) {
    val health by viewModel.health.collectAsStateWithLifecycle()
    val conversationId by viewModel.conversationId.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { viewModel.checkConnection() }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Connection", style = MaterialTheme.typography.titleMedium)
                InfoRow("Backend URL", BuildConfig.API_BASE_URL)
                val h = health.value
                when {
                    health.loading -> Text("Checking…")
                    health.error != null -> Text(health.error!!, color = MaterialTheme.colorScheme.error)
                    h != null -> {
                        InfoRow("Backend", "ok (v${h.version})")
                        InfoRow("MCP server", h.mcpServer)
                        InfoRow("AI API", h.aiApi)
                    }
                }
                OutlinedButton(onClick = viewModel::checkConnection) { Text("Check again") }
            }
        }
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Conversation", style = MaterialTheme.typography.titleMedium)
                Text(conversationId, style = MaterialTheme.typography.bodySmall)
                Button(onClick = viewModel::newConversation) { Text("Start new conversation") }
            }
        }
        Text(
            "To use another backend address, set API_BASE_URL in android/local.properties and rebuild.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun InfoRow(label: String, value: String) {
    Row(
        Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(label, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value)
    }
}
