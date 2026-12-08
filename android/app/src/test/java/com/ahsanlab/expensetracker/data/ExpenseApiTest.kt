package com.ahsanlab.expensetracker.data

import com.ahsanlab.expensetracker.di.NetworkModule
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.MediaType.Companion.toMediaType
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory

/** The real Retrofit/OkHttp/JSON setup against a local mock HTTP server. */
class ExpenseApiTest {
    private val server = MockWebServer()
    private val json: Json = NetworkModule.provideJson()
    private lateinit var repository: ExpenseRepository

    @Before
    fun setUp() {
        server.start()
        val api = Retrofit.Builder()
            .baseUrl(server.url("/"))
            .client(NetworkModule.provideOkHttpClient())
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()
            .create(ExpenseApi::class.java)
        repository = NetworkExpenseRepository(api, json)
    }

    @After
    fun tearDown() = server.close()

    private fun respond(code: Int, body: String) = server.enqueue(
        MockResponse.Builder().code(code).addHeader("Content-Type", "application/json").body(body).build(),
    )

    @Test
    fun chatSendsTheContractAndParsesACompletedAdd() = runTest {
        respond(200, COMPLETED_ADD)

        val response = repository.chat("conversation-001", "Add 500 taka for lunch today")

        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/chat", request.url.encodedPath)
        val sent = json.parseToJsonElement(request.body!!.utf8()).jsonObject
        assertEquals("conversation-001", sent["conversation_id"]!!.jsonPrimitive.content)
        assertEquals("Add 500 taka for lunch today", sent["message"]!!.jsonPrimitive.content)

        assertEquals(Action("add_expense", ActionStatus.COMPLETED), response.action)
        assertNull(response.confirmation)
        val cards = response.expenseCards(json)
        assertEquals(1, cards.size)
        assertEquals(Expense("EXP-004", "2026-12-08", 500.0, "BDT", "Food", "Lunch", "Cash", "2026-12-08T12:00:00+06:00", "2026-12-08T12:00:00+06:00"), cards[0])
    }

    @Test
    fun pendingConfirmationAndConfirmRequest() = runTest {
        respond(200, PENDING_DELETE)
        val pending = repository.chat("c1", "delete the electricity bill")
        assertEquals(ActionStatus.PENDING, pending.action.status)
        assertEquals("conf_abc", pending.confirmation!!.confirmationId)
        assertEquals("EXP-003", pending.confirmation!!.expense!!.id)
        server.takeRequest()

        respond(200, """{"conversation_id":"c1","message":"Okay, I cancelled that.","action":{"type":"delete_expense","status":"cancelled"}}""")
        val cancelled = repository.confirm("c1", "conf_abc", confirmed = false)
        assertEquals(ActionStatus.CANCELLED, cancelled.action.status)

        val request = server.takeRequest()
        assertEquals("/chat/confirm", request.url.encodedPath)
        assertEquals(
            """{"conversation_id":"c1","confirmation_id":"conf_abc","confirmed":false}""",
            request.body!!.utf8(),
        )
    }

    @Test
    fun candidatesAndListsBecomeCards() = runTest {
        respond(200, CANDIDATES)
        val response = repository.chat("c1", "delete the coffee")
        assertEquals(listOf("EXP-002", "EXP-001"), response.expenseCards(json).map { it.id })
    }

    @Test
    fun expensesSummaryAndHealth() = runTest {
        respond(200, """{"count":1,"expenses":[$EXPENSE]}""")
        assertEquals("Lunch", repository.expenses(limit = 20).expenses.single().description)
        assertEquals("/expenses?limit=20", server.takeRequest().target)

        respond(200, SUMMARY)
        val summary = repository.monthlySummary(2026, 12)
        assertEquals("/expenses/summary?year=2026&month=12", server.takeRequest().target)
        assertEquals(950.0, summary.total, 0.0)
        assertEquals(88.8, summary.categories.first().percentage, 0.0)
        assertEquals(DailyTotal("2026-12-08", 500.0), summary.daily.last())

        respond(200, """{"currency":"BDT","months":[{"month":"2026-11","total":0.0,"count":0},{"month":"2026-12","total":950.0,"count":3}]}""")
        val trend = repository.trend(2)
        assertEquals("/expenses/trend?months=2", server.takeRequest().target)
        assertEquals(listOf(MonthTotal("2026-11", 0.0, 0), MonthTotal("2026-12", 950.0, 3)), trend.months)

        respond(200, """{"status":"degraded","service":"expense-tracker-backend","version":"0.1.0","mcp_server":"ok","ai_api":"unavailable"}""")
        assertEquals("unavailable", repository.health().aiApi)
    }

    @Test
    fun backendErrorsBecomeReadableMessages() = runTest {
        respond(503, """{"error":{"code":"mcp_unavailable","message":"Cannot reach the MCP server"}}""")
        assertApiError("mcp_unavailable", "Cannot reach the MCP server") { repository.chat("c1", "hi") }

        respond(404, """{"error":{"code":"confirmation_not_found","message":"This confirmation does not exist"}}""")
        assertApiError("confirmation_not_found", "This confirmation does not exist") {
            repository.confirm("c1", "conf_x", true)
        }

        respond(422, """{"error":{"code":"invalid_request","message":"Invalid request: message: too short"}}""")
        assertApiError("invalid_request", "Invalid request: message: too short") { repository.chat("c1", "") }

        respond(422, "{}")
        assertApiError("invalid", "The server rejected the request (invalid input).") { repository.chat("c1", "") }

        respond(500, "Internal Server Error")
        assertApiError("http_500", "Server error (HTTP 500).") { repository.expenses() }
    }

    @Test
    fun serverDownIsANetworkError() = runTest {
        server.close()
        assertApiError("network", "Can't reach the expense server. Is the backend running?") {
            repository.expenses()
        }
    }

    private suspend fun assertApiError(code: String, message: String, block: suspend () -> Unit) {
        try {
            block()
            fail("expected ApiException")
        } catch (e: ApiException) {
            assertEquals(code, e.code)
            assertTrue(e.message!!, e.message!!.startsWith(message))
        }
    }

    companion object {
        const val EXPENSE = """{"expense_id":"EXP-004","date":"2026-12-08","amount":500.0,"currency":"BDT","category":"Food","description":"Lunch","payment_method":"Cash","created_at":"2026-12-08T12:00:00+06:00","updated_at":"2026-12-08T12:00:00+06:00"}"""
        const val COMPLETED_ADD = """{"conversation_id":"conversation-001","message":"Added Lunch (৳500, Food, 08 Dec 2026) as EXP-004.","action":{"type":"add_expense","status":"completed"},"data":$EXPENSE}"""
        const val ELECTRICITY = """{"expense_id":"EXP-003","date":"2025-03-03","amount":1500.0,"currency":"BDT","category":"Bills","description":"Electricity bill","payment_method":"Cash"}"""
        const val PENDING_DELETE = """{"conversation_id":"c1","message":"Delete EXP-003?","action":{"type":"delete_expense","status":"pending_confirmation"},"data":$ELECTRICITY,"confirmation":{"confirmation_id":"conf_abc","expires_at":"2026-12-08T09:10:00Z","tool":"delete_expense","arguments":{"expense_id":"EXP-003"},"expense":$ELECTRICITY}}"""
        const val CANDIDATES = """{"conversation_id":"c1","message":"Which one?","action":{"type":"delete_expense","status":"needs_clarification"},"data":{"candidates":[{"expense_id":"EXP-002","date":"2025-03-02","amount":250,"category":"Food","description":"Coffee with friends","payment_method":"Cash"},{"expense_id":"EXP-001","date":"2025-03-01","amount":200,"category":"Food","description":"Coffee at office","payment_method":"Cash"}]}}"""
        const val SUMMARY = """{"year":2026,"month":12,"start_date":"2026-12-01","end_date":"2026-12-31","currency":"BDT","total":950.0,"count":3,"average":316.67,"highest":$EXPENSE,"categories":[{"category":"Food","total":950.0,"count":3,"percentage":88.8}],"daily":[{"date":"2026-12-01","total":450.0},{"date":"2026-12-08","total":500.0}]}"""
    }
}
