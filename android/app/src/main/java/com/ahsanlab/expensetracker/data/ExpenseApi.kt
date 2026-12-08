package com.ahsanlab.expensetracker.data

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

interface ExpenseApi {
    @POST("chat")
    suspend fun chat(@Body body: ChatRequest): ChatResponse

    @POST("chat/confirm")
    suspend fun confirm(@Body body: ConfirmRequest): ChatResponse

    @GET("expenses")
    suspend fun expenses(
        @Query("start_date") startDate: String? = null,
        @Query("end_date") endDate: String? = null,
        @Query("category") category: String? = null,
        @Query("limit") limit: Int = 100,
    ): ExpenseList

    @GET("expenses/summary")
    suspend fun monthlySummary(@Query("year") year: Int, @Query("month") month: Int): MonthlySummary

    @GET("expenses/trend")
    suspend fun trend(@Query("months") months: Int): SpendingTrend

    @GET("expenses/{id}")
    suspend fun expense(@Path("id") id: String): Expense

    @GET("health")
    suspend fun health(): Health
}
