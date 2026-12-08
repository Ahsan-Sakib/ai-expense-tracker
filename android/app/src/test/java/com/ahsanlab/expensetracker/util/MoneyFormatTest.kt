package com.ahsanlab.expensetracker.util

import org.junit.Assert.assertEquals
import org.junit.Test
import java.math.BigDecimal

class MoneyFormatTest {
    @Test fun wholeAmountsHaveNoDecimals() = assertEquals("৳500", MoneyFormat.bdt(500.0))
    @Test fun thousandsAreGrouped() = assertEquals("৳1,500", MoneyFormat.bdt(1500.0))
    @Test fun fractionalAmountsShowTwoDecimals() = assertEquals("৳99.50", MoneyFormat.bdt(99.5))
    @Test fun roundsHalfUp() = assertEquals("৳10.13", MoneyFormat.bdt(BigDecimal("10.125")))
    @Test fun zero() = assertEquals("৳0", MoneyFormat.bdt(0.0))
    @Test fun negative() = assertEquals("-৳200", MoneyFormat.bdt(-200.0))
}
