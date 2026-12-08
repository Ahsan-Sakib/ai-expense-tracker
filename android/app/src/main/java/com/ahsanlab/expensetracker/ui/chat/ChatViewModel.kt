package com.ahsanlab.expensetracker.ui.chat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.ahsanlab.expensetracker.data.ActionStatus
import com.ahsanlab.expensetracker.data.ChatResponse
import com.ahsanlab.expensetracker.data.ConversationSession
import com.ahsanlab.expensetracker.data.Expense
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.data.PendingConfirmation
import com.ahsanlab.expensetracker.data.expenseCards
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import javax.inject.Inject

data class ChatMessage(
    val id: Long,
    val fromUser: Boolean,
    val text: String,
    val expenses: List<Expense> = emptyList(),
    val confirmation: PendingConfirmation? = null,
    val isError: Boolean = false,
)

data class ChatUiState(
    val messages: List<ChatMessage> = emptyList(),
    val isSending: Boolean = false,
)

@HiltViewModel
class ChatViewModel @Inject constructor(
    private val repository: ExpenseRepository,
    private val session: ConversationSession,
    private val json: Json,
) : ViewModel() {

    private val _state = MutableStateFlow(ChatUiState())
    val state: StateFlow<ChatUiState> = _state.asStateFlow()
    private var nextId = 0L

    init {
        viewModelScope.launch {
            session.id.drop(1).collect { _state.value = ChatUiState() }
        }
    }

    fun send(text: String) {
        val message = text.trim()
        if (message.isEmpty() || _state.value.isSending) return
        addMessage(ChatMessage(nextId++, fromUser = true, text = message))
        request { repository.chat(session.id.value, message) }
    }

    /** Confirm or cancel the pending operation shown on message [messageId]. */
    fun answer(messageId: Long, confirmed: Boolean) {
        if (_state.value.isSending) return
        val pending = _state.value.messages.find { it.id == messageId }?.confirmation ?: return
        request(onSuccess = { removeConfirmation(messageId) }) {
            repository.confirm(session.id.value, pending.confirmationId, confirmed)
        }
    }

    private fun request(onSuccess: () -> Unit = {}, call: suspend () -> ChatResponse) {
        val conversationId = session.id.value
        _state.update { it.copy(isSending = true) }
        viewModelScope.launch {
            try {
                val response = call()
                if (session.id.value != conversationId) return@launch
                onSuccess()
                addMessage(
                    ChatMessage(
                        id = nextId++,
                        fromUser = false,
                        text = response.message,
                        expenses = response.expenseCards(json),
                        confirmation = response.confirmation,
                        isError = response.action.status == ActionStatus.FAILED,
                    ),
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                val text = e.message ?: "Something went wrong."
                addMessage(ChatMessage(nextId++, fromUser = false, text = text, isError = true))
            } finally {
                _state.update { it.copy(isSending = false) }
            }
        }
    }

    private fun addMessage(message: ChatMessage) {
        _state.update { it.copy(messages = it.messages + message) }
    }

    private fun removeConfirmation(messageId: Long) {
        _state.update { state ->
            state.copy(
                messages = state.messages.map {
                    if (it.id == messageId) it.copy(confirmation = null) else it
                },
            )
        }
    }
}
