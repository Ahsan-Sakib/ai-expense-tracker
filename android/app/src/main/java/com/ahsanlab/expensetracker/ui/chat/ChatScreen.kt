package com.ahsanlab.expensetracker.ui.chat

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.ahsanlab.expensetracker.ui.components.ExpenseCard

private val EXAMPLES = listOf(
    "Add 500 taka for lunch today",
    "Show my five most recent transactions",
    "How much did I spend on food this month?",
    "Give me a monthly expense summary",
)

@Composable
fun ChatScreen(onExpenseClick: (String) -> Unit, viewModel: ChatViewModel = hiltViewModel()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    var input by rememberSaveable { mutableStateOf("") }
    val listState = rememberLazyListState()

    LaunchedEffect(state.messages.size, state.isSending) {
        val count = state.messages.size + if (state.isSending) 1 else 0
        if (count > 0) listState.animateScrollToItem(count - 1)
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        Box(Modifier.weight(1f)) {
            if (state.messages.isEmpty()) {
                Examples(onPick = { input = it })
            }
            LazyColumn(
                state = listState,
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(state.messages, key = { it.id }) { message ->
                    MessageItem(
                        message = message,
                        busy = state.isSending,
                        onAnswer = { confirmed -> viewModel.answer(message.id, confirmed) },
                        onExpenseClick = onExpenseClick,
                    )
                }
                if (state.isSending) {
                    item { TypingIndicator() }
                }
            }
        }
        InputRow(
            value = input,
            onValueChange = { input = it },
            enabled = !state.isSending,
            onSend = {
                viewModel.send(input)
                input = ""
            },
        )
    }
}

@Composable
private fun MessageItem(
    message: ChatMessage,
    busy: Boolean,
    onAnswer: (Boolean) -> Unit,
    onExpenseClick: (String) -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = if (message.fromUser) Alignment.End else Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Bubble(message)
        message.expenses.forEach { expense ->
            ExpenseCard(expense, Modifier.widthIn(max = 360.dp), onClick = { onExpenseClick(expense.id) })
        }
        if (message.confirmation != null) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { onAnswer(true) }, enabled = !busy) { Text("Confirm") }
                OutlinedButton(onClick = { onAnswer(false) }, enabled = !busy) { Text("Cancel") }
            }
        }
    }
}

@Composable
private fun Bubble(message: ChatMessage) {
    val colors = MaterialTheme.colorScheme
    val background = when {
        message.fromUser -> colors.primary
        message.isError -> colors.errorContainer
        else -> colors.surfaceVariant
    }
    val content = when {
        message.fromUser -> colors.onPrimary
        message.isError -> colors.onErrorContainer
        else -> colors.onSurfaceVariant
    }
    Surface(
        color = background,
        contentColor = content,
        shape = RoundedCornerShape(16.dp),
        modifier = Modifier.widthIn(max = 320.dp),
    ) {
        Text(message.text, modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}

@Composable
private fun TypingIndicator() {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
        Text("Thinking…", style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun Examples(onPick: (String) -> Unit) {
    Card(
        modifier = Modifier.padding(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLow),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Track expenses by chatting", style = MaterialTheme.typography.titleMedium)
            Text("Try one of these:", style = MaterialTheme.typography.bodySmall)
            EXAMPLES.forEach { example ->
                SuggestionChip(onClick = { onPick(example) }, label = { Text(example) })
            }
        }
    }
}

@Composable
private fun InputRow(value: String, onValueChange: (String) -> Unit, enabled: Boolean, onSend: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.weight(1f),
            placeholder = { Text("e.g. Add 200 taka for coffee") },
            maxLines = 4,
        )
        FilledIconButton(onClick = onSend, enabled = enabled && value.isNotBlank()) {
            Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Send")
        }
    }
}
