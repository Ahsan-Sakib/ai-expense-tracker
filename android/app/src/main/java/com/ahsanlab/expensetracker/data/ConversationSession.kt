package com.ahsanlab.expensetracker.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

/** The current conversation ID. Starting a new one clears the chat and the backend context. */
@Singleton
class ConversationSession @Inject constructor() {
    private val _id = MutableStateFlow(newId())
    val id: StateFlow<String> = _id.asStateFlow()

    fun startNew() {
        _id.value = newId()
    }

    private fun newId() = "android-${UUID.randomUUID()}"
}
