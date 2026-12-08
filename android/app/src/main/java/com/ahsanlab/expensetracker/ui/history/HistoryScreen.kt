package com.ahsanlab.expensetracker.ui.history

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ahsanlab.expensetracker.data.Expense
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.ui.LoadState
import com.ahsanlab.expensetracker.ui.components.CenteredMessage
import com.ahsanlab.expensetracker.ui.components.ExpenseCard
import com.ahsanlab.expensetracker.ui.load
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class HistoryViewModel @Inject constructor(private val repository: ExpenseRepository) : ViewModel() {
    private val _state = MutableStateFlow(LoadState<List<Expense>>())
    val state = _state.asStateFlow()

    fun refresh() {
        viewModelScope.launch { _state.load { repository.expenses().expenses } }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HistoryScreen(onExpenseClick: (String) -> Unit, viewModel: HistoryViewModel = hiltViewModel()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { viewModel.refresh() }

    PullToRefreshBox(
        isRefreshing = state.loading,
        onRefresh = viewModel::refresh,
        modifier = Modifier.fillMaxSize(),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val expenses = state.value.orEmpty()
            when {
                state.error != null -> item { CenteredMessage(state.error!!, onRetry = viewModel::refresh) }
                expenses.isEmpty() && !state.loading -> item { CenteredMessage("No expenses yet.") }
            }
            items(expenses, key = { it.id }) { expense ->
                ExpenseCard(expense, onClick = { onExpenseClick(expense.id) })
            }
        }
    }
}
