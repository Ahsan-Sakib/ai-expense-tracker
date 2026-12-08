package com.ahsanlab.expensetracker.data

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import retrofit2.HttpException
import java.io.IOException
import javax.inject.Inject

class ApiException(message: String, val code: String? = null) : Exception(message)

interface ExpenseRepository {
    suspend fun chat(conversationId: String, message: String): ChatResponse
    suspend fun confirm(conversationId: String, confirmationId: String, confirmed: Boolean): ChatResponse
    suspend fun expenses(limit: Int = 100): ExpenseList
    suspend fun expense(id: String): Expense
    suspend fun monthlySummary(year: Int, month: Int): MonthlySummary
    suspend fun trend(months: Int = 6): SpendingTrend
    suspend fun health(): Health
}

class NetworkExpenseRepository @Inject constructor(
    private val api: ExpenseApi,
    private val json: Json,
) : ExpenseRepository {

    override suspend fun chat(conversationId: String, message: String) =
        call { api.chat(ChatRequest(conversationId, message)) }

    override suspend fun confirm(conversationId: String, confirmationId: String, confirmed: Boolean) =
        call { api.confirm(ConfirmRequest(conversationId, confirmationId, confirmed)) }

    override suspend fun expenses(limit: Int) = call { api.expenses(limit = limit) }

    override suspend fun expense(id: String) = call { api.expense(id) }

    override suspend fun monthlySummary(year: Int, month: Int) = call { api.monthlySummary(year, month) }

    override suspend fun trend(months: Int) = call { api.trend(months) }

    override suspend fun health() = call { api.health() }

    private suspend fun <T> call(block: suspend () -> T): T =
        try {
            block()
        } catch (e: HttpException) {
            throw apiError(json, e.code(), e.response()?.errorBody()?.string())
        } catch (e: IOException) {
            throw ApiException("Can't reach the expense server. Is the backend running?", "network")
        }
}

/** Reads the backend's {"error": {code, message}} from an error response. */
fun apiError(json: Json, status: Int, body: String?): ApiException {
    val root = runCatching { json.parseToJsonElement(body.orEmpty()).jsonObject }.getOrNull()
    val error = root?.get("error") as? JsonObject
    val code = error?.get("code")?.jsonPrimitive?.contentOrNull
    val message = error?.get("message")?.jsonPrimitive?.contentOrNull
    return when {
        message != null -> ApiException(message, code)
        status == 422 -> ApiException("The server rejected the request (invalid input).", "invalid")
        else -> ApiException("Server error (HTTP $status).", "http_$status")
    }
}

/** Expenses to show as cards under a chat reply: one expense, a list, or candidates. */
fun ChatResponse.expenseCards(json: Json): List<Expense> {
    val data = data ?: return emptyList()
    val list = (data["expenses"] ?: data["candidates"]) as? JsonArray
    return runCatching {
        when {
            "expense_id" in data -> listOf(json.decodeFromJsonElement(Expense.serializer(), data))
            list != null -> list.map { json.decodeFromJsonElement(Expense.serializer(), it) }
            else -> emptyList()
        }
    }.getOrDefault(emptyList())
}
