package com.ahsanlab.expensetracker.util

import java.math.BigDecimal
import java.math.RoundingMode
import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.util.Locale

/** Formats amounts as Bangladeshi Taka, e.g. 1500 -> "৳1,500", 99.5 -> "৳99.50". */
object MoneyFormat {
    private const val TAKA = "৳"

    fun bdt(amount: BigDecimal): String {
        val scaled = amount.setScale(2, RoundingMode.HALF_UP)
        val pattern = if (scaled.stripTrailingZeros().scale() <= 0) "#,##0" else "#,##0.00"
        val formatted = DecimalFormat(pattern, DecimalFormatSymbols(Locale.US)).format(scaled.abs())
        return (if (scaled.signum() < 0) "-" else "") + TAKA + formatted
    }

    fun bdt(amount: Double): String = bdt(BigDecimal.valueOf(amount))
}
