package com.ahsanlab.expensetracker.ui.summary

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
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
import com.ahsanlab.expensetracker.data.MonthTotal
import com.ahsanlab.expensetracker.data.MonthlySummary
import com.ahsanlab.expensetracker.data.SpendingTrend
import com.ahsanlab.expensetracker.ui.LoadState
import com.ahsanlab.expensetracker.ui.components.BarChart
import com.ahsanlab.expensetracker.ui.components.CenteredMessage
import com.ahsanlab.expensetracker.ui.components.ExpenseCard
import com.ahsanlab.expensetracker.ui.components.SegmentedBar
import com.ahsanlab.expensetracker.ui.components.Swatch
import com.ahsanlab.expensetracker.ui.components.categoryColor
import com.ahsanlab.expensetracker.ui.load
import com.ahsanlab.expensetracker.util.DateFormat
import com.ahsanlab.expensetracker.util.MoneyFormat
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.time.YearMonth
import java.time.format.TextStyle
import java.util.Locale
import javax.inject.Inject

const val TREND_MONTHS = 6

@HiltViewModel
class SummaryViewModel @Inject constructor(private val repository: ExpenseRepository) : ViewModel() {
    private val _month = MutableStateFlow(YearMonth.now())
    val month = _month.asStateFlow()
    private val _state = MutableStateFlow(LoadState<MonthlySummary>())
    val state = _state.asStateFlow()
    private val _trend = MutableStateFlow(LoadState<SpendingTrend>())
    val trend = _trend.asStateFlow()

    init {
        refresh()
    }

    fun previousMonth() = show(_month.value.minusMonths(1))

    fun nextMonth() = show(_month.value.plusMonths(1))

    fun refresh() {
        loadMonth()
        viewModelScope.launch { _trend.load { repository.trend(TREND_MONTHS) } }
    }

    private fun loadMonth() {
        val month = _month.value
        viewModelScope.launch { _state.load { repository.monthlySummary(month.year, month.monthValue) } }
    }

    private fun show(month: YearMonth) {
        _month.value = month
        loadMonth()
    }
}

/** Amount spent on each day of the summary's month (zero for days without expenses). */
fun dailyAmounts(summary: MonthlySummary): List<Double> {
    val byDate = summary.daily.associate { it.date to it.total }
    val month = YearMonth.of(summary.year, summary.month)
    return (1..month.lengthOfMonth()).map { day -> byDate[month.atDay(day).toString()] ?: 0.0 }
}

private fun monthName(month: MonthTotal, style: TextStyle): String =
    YearMonth.parse(month.month).month.getDisplayName(style, Locale.ENGLISH)

@Composable
fun MonthlySummaryScreen(onExpenseClick: (String) -> Unit, viewModel: SummaryViewModel = hiltViewModel()) {
    val trend by viewModel.trend.collectAsStateWithLifecycle()

    SummaryLayout(viewModel, footer = { trend.value?.let { TrendCard(it) } }) { summary ->
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Total spent", style = MaterialTheme.typography.labelLarge)
                Text(MoneyFormat.bdt(summary.total), style = MaterialTheme.typography.displaySmall)
                Stat("Transactions", summary.count.toString())
                Stat("Average transaction", MoneyFormat.bdt(summary.average))
            }
        }
        ChartCard("Spending per day") {
            val amounts = dailyAmounts(summary)
            val month = YearMonth.of(summary.year, summary.month)
            BarChart(
                values = amounts,
                labels = amounts.indices.map { i -> if (i % 7 == 0) "${i + 1}" else "" },
                describe = { i -> "${DateFormat.long(month.atDay(i + 1).toString())}: ${MoneyFormat.bdt(amounts[i])}" },
                contentDescription = "Daily spending chart for ${DateFormat.month(month)}",
            )
        }
        summary.highest?.let { highest ->
            Text("Highest expense", style = MaterialTheme.typography.titleSmall)
            ExpenseCard(highest, onClick = { onExpenseClick(highest.id) })
        }
    }
}

@Composable
private fun TrendCard(trend: SpendingTrend) {
    ChartCard("Last $TREND_MONTHS months") {
        BarChart(
            values = trend.months.map { it.total },
            labels = trend.months.map { monthName(it, TextStyle.SHORT) },
            describe = { i ->
                val m = trend.months[i]
                "${monthName(m, TextStyle.FULL)}: ${MoneyFormat.bdt(m.total)} (${m.count} expenses)"
            },
            contentDescription = "Monthly spending for the last $TREND_MONTHS months",
        )
    }
}

@Composable
fun CategoryBreakdownScreen(viewModel: SummaryViewModel = hiltViewModel()) {
    SummaryLayout(viewModel) { summary ->
        SegmentedBar(summary.categories.map { categoryColor(it.category) to it.total })
        summary.categories.forEach { category ->
            val color = categoryColor(category.category)
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Swatch(color)
                    Text(category.category, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                    Text("${MoneyFormat.bdt(category.total)} · ${category.percentage}%")
                }
                LinearProgressIndicator(
                    progress = { (category.percentage / 100).toFloat() },
                    modifier = Modifier.fillMaxWidth(),
                    color = color,
                    trackColor = color.copy(alpha = 0.2f),
                    gapSize = 0.dp,
                    drawStopIndicator = {},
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
private fun SummaryLayout(
    viewModel: SummaryViewModel,
    footer: @Composable () -> Unit = {},
    content: @Composable ColumnScope.(MonthlySummary) -> Unit,
) {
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
            state.error != null -> CenteredMessage(state.error!!, onRetry = viewModel::refresh)
            summary != null && summary.count == 0 -> CenteredMessage("No expenses this month.")
            summary != null -> content(summary)
        }
        footer()
    }
}

@Composable
private fun ChartCard(title: String, content: @Composable () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleSmall)
            content()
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
