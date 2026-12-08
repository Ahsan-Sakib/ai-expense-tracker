package com.ahsanlab.expensetracker.ui

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update

data class LoadState<T>(
    val loading: Boolean = false,
    val value: T? = null,
    val error: String? = null,
)

/** Runs [block] and publishes loading / value / error into this state. */
suspend fun <T> MutableStateFlow<LoadState<T>>.load(block: suspend () -> T) {
    update { it.copy(loading = true, error = null) }
    try {
        val result = block()
        update { LoadState(value = result) }
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        update { it.copy(loading = false, error = e.message ?: "Something went wrong.") }
    }
}
