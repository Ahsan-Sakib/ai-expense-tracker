package com.ahsanlab.expensetracker.util

import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.YearMonth

class DateFormatTest {
    @Test fun longDate() = assertEquals("08 December 2026", DateFormat.long("2026-12-08"))
    @Test fun invalidDateIsReturnedAsIs() = assertEquals("yesterday", DateFormat.long("yesterday"))
    @Test fun month() = assertEquals("March 2025", DateFormat.month(YearMonth.of(2025, 3)))
}
