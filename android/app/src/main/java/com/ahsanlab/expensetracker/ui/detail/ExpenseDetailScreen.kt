package com.ahsanlab.expensetracker.ui.detail

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ahsanlab.expensetracker.data.Expense
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.ui.LoadState
import com.ahsanlab.expensetracker.ui.components.CenteredMessage
import com.ahsanlab.expensetracker.ui.load
import com.ahsanlab.expensetracker.util.DateFormat
import com.ahsanlab.expensetracker.util.MoneyFormat
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class ExpenseDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: ExpenseRepository,
) : ViewModel() {
    private val id: String = checkNotNull(savedStateHandle["id"])
    private val _state = MutableStateFlow(LoadState<Expense>())
    val state = _state.asStateFlow()

    init {
        refresh()
    }

    fun refresh() {
        viewModelScope.launch { _state.load { repository.expense(id) } }
    }
}

@Composable
fun ExpenseDetailScreen(viewModel: ExpenseDetailViewModel = hiltViewModel()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val expense = state.value
    when {
        state.loading -> CircularProgressIndicator(Modifier.padding(32.dp))
        state.error != null -> CenteredMessage(state.error!!, onRetry = viewModel::refresh)
        expense != null -> Column(
            modifier = Modifier.fillMaxSize().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(MoneyFormat.bdt(expense.amount), style = MaterialTheme.typography.displaySmall)
            Text(expense.description, style = MaterialTheme.typography.titleLarge)
            HorizontalDivider()
            Field("Expense ID", expense.id)
            Field("Date", DateFormat.long(expense.date))
            Field("Category", expense.category)
            Field("Payment method", expense.paymentMethod)
            Field("Currency", expense.currency)
            expense.createdAt?.let { Field("Created", it) }
            expense.updatedAt?.let { Field("Updated", it) }
        }
    }
}

@Composable
private fun Field(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value)
    }
}
