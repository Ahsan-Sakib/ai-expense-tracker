package com.ahsanlab.expensetracker.util

import java.time.LocalDate
import java.time.YearMonth
import java.time.format.DateTimeFormatter
import java.util.Locale

object DateFormat {
    private val long = DateTimeFormatter.ofPattern("dd MMMM yyyy", Locale.ENGLISH)
    private val month = DateTimeFormatter.ofPattern("MMMM yyyy", Locale.ENGLISH)

    /** "2026-12-08" -> "08 December 2026" (returns the input unchanged if it is not a date). */
    fun long(isoDate: String): String =
        runCatching { LocalDate.parse(isoDate).format(long) }.getOrDefault(isoDate)

    fun month(value: YearMonth): String = value.format(month)
}
