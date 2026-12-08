package com.ahsanlab.expensetracker.ui

import com.ahsanlab.expensetracker.data.ApiException
import com.ahsanlab.expensetracker.data.ChatResponse
import com.ahsanlab.expensetracker.data.DailyTotal
import com.ahsanlab.expensetracker.data.Expense
import com.ahsanlab.expensetracker.data.ExpenseList
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.data.Health
import com.ahsanlab.expensetracker.data.MonthTotal
import com.ahsanlab.expensetracker.data.MonthlySummary
import com.ahsanlab.expensetracker.data.SpendingTrend
import com.ahsanlab.expensetracker.ui.summary.SummaryViewModel
import com.ahsanlab.expensetracker.ui.summary.TREND_MONTHS
import com.ahsanlab.expensetracker.ui.summary.dailyAmounts
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test
import java.time.YearMonth

private class SummaryRepository : ExpenseRepository {
    val requested = mutableListOf<String>()
    var failSummary = false

    override suspend fun monthlySummary(year: Int, month: Int): MonthlySummary {
        requested += "summary:$year-$month"
        if (failSummary) throw ApiException("Can't reach the expense server.", "network")
        return MonthlySummary(year, month, 100.0, 1, 100.0)
    }

    override suspend fun trend(months: Int): SpendingTrend {
        requested += "trend:$months"
        return SpendingTrend(listOf(MonthTotal("2026-12", 100.0, 1)))
    }

    override suspend fun chat(conversationId: String, message: String): ChatResponse = error("unused")
    override suspend fun confirm(conversationId: String, confirmationId: String, confirmed: Boolean): ChatResponse =
        error("unused")
    override suspend fun expenses(limit: Int) = ExpenseList(0, emptyList())
    override suspend fun expense(id: String): Expense = error("unused")
    override suspend fun health() = Health("ok", "0.1.0", "ok", "ok")
}

@OptIn(ExperimentalCoroutinesApi::class)
class SummaryViewModelTest {
    private val repository = SummaryRepository()

    @Before
    fun setUp() = Dispatchers.setMain(StandardTestDispatcher())

    @After
    fun tearDown() = Dispatchers.resetMain()

    @Test
    fun loadsTheCurrentMonthAndTheTrend() = runTest {
        val vm = SummaryViewModel(repository)
        advanceUntilIdle()
        val now = YearMonth.now()
        assertEquals(listOf("summary:${now.year}-${now.monthValue}", "trend:$TREND_MONTHS"), repository.requested)
        assertEquals(100.0, vm.state.value.value!!.total, 0.0)
        assertEquals(1, vm.trend.value.value!!.months.size)
    }

    @Test
    fun changingMonthReloadsOnlyThatMonth() = runTest {
        val vm = SummaryViewModel(repository)
        advanceUntilIdle()
        repository.requested.clear()

        vm.previousMonth()
        advanceUntilIdle()

        val previous = YearMonth.now().minusMonths(1)
        assertEquals(previous, vm.month.value)
        assertEquals(listOf("summary:${previous.year}-${previous.monthValue}"), repository.requested)
    }

    @Test
    fun errorIsShownAndRetryRecovers() = runTest {
        repository.failSummary = true
        val vm = SummaryViewModel(repository)
        advanceUntilIdle()
        assertEquals("Can't reach the expense server.", vm.state.value.error)

        repository.failSummary = false
        vm.refresh()
        advanceUntilIdle()
        assertNull(vm.state.value.error)
        assertEquals(100.0, vm.state.value.value!!.total, 0.0)
    }

    @Test
    fun dailyAmountsCoverEveryDayOfTheMonth() {
        val summary = MonthlySummary(
            2025, 2, 300.0, 2, 150.0,
            daily = listOf(DailyTotal("2025-02-01", 100.0), DailyTotal("2025-02-28", 200.0)),
        )
        val amounts = dailyAmounts(summary)
        assertEquals(28, amounts.size)
        assertEquals(100.0, amounts.first(), 0.0)
        assertEquals(200.0, amounts.last(), 0.0)
        assertEquals(300.0, amounts.sum(), 0.0)
    }
}
