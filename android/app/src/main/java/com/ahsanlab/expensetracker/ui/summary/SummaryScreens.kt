package com.ahsanlab.expensetracker.ui.summary

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.ViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.data.MonthlySummary
import com.ahsanlab.expensetracker.ui.LoadState
import com.ahsanlab.expensetracker.ui.components.CenteredMessage
import com.ahsanlab.expensetracker.ui.components.ExpenseCard
import com.ahsanlab.expensetracker.ui.load
import com.ahsanlab.expensetracker.util.DateFormat
import com.ahsanlab.expensetracker.util.MoneyFormat
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.time.YearMonth
import javax.inject.Inject

@HiltViewModel
class SummaryViewModel @Inject constructor(private val repository: ExpenseRepository) : ViewModel() {
    private val _month = MutableStateFlow(YearMonth.now())
    val month = _month.asStateFlow()
    private val _state = MutableStateFlow(LoadState<MonthlySummary>())
    val state = _state.asStateFlow()

    init {
        refresh()
    }

    fun previousMonth() = show(_month.value.minusMonths(1))

    fun nextMonth() = show(_month.value.plusMonths(1))

    fun refresh() {
        val month = _month.value
        viewModelScope.launch { _state.load { repository.monthlySummary(month.year, month.monthValue) } }
    }

    private fun show(month: YearMonth) {
        _month.value = month
        refresh()
    }
}

@Composable
fun MonthlySummaryScreen(onExpenseClick: (String) -> Unit, viewModel: SummaryViewModel = hiltViewModel()) {
    SummaryLayout(viewModel) { summary ->
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Total spent", style = MaterialTheme.typography.labelLarge)
                Text(MoneyFormat.bdt(summary.total), style = MaterialTheme.typography.displaySmall)
                Stat("Transactions", summary.count.toString())
                Stat("Average transaction", MoneyFormat.bdt(summary.average))
            }
        }
        summary.highest?.let { highest ->
            Text("Highest expense", style = MaterialTheme.typography.titleSmall)
            ExpenseCard(highest, onClick = { onExpenseClick(highest.id) })
        }
    }
}

@Composable
fun CategoryBreakdownScreen(viewModel: SummaryViewModel = hiltViewModel()) {
    SummaryLayout(viewModel) { summary ->
        summary.categories.forEach { category ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(category.category, style = MaterialTheme.typography.titleSmall)
                    Text("${MoneyFormat.bdt(category.total)} · ${category.percentage}%")
                }
                LinearProgressIndicator(
                    progress = { (category.percentage / 100).toFloat() },
                    modifier = Modifier.fillMaxWidth(),
                )
                Text(
                    "${category.count} transaction${if (category.count == 1) "" else "s"}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

/** Month selector + loading/error/empty handling shared by both summary screens. */
@Composable
private fun SummaryLayout(viewModel: SummaryViewModel, content: @Composable (MonthlySummary) -> Unit) {
    val month by viewModel.month.collectAsStateWithLifecycle()
    val state by viewModel.state.collectAsStateWithLifecycle()
    val summary = state.value

    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = viewModel::previousMonth) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, contentDescription = "Previous month")
            }
            Text(
                DateFormat.month(month),
                style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.weight(1f),
            )
            IconButton(onClick = viewModel::nextMonth, enabled = month < YearMonth.now()) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = "Next month")
            }
        }
        when {
            state.loading -> LinearProgressIndicator(Modifier.fillMaxWidth())
            state.error != null -> CenteredMessage(state.error!!)
            summary != null && summary.count == 0 -> CenteredMessage("No expenses this month.")
            summary != null -> content(summary)
        }
    }
}

@Composable
private fun Stat(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value)
    }
}
