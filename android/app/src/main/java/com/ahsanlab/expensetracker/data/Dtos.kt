package com.ahsanlab.expensetracker.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

// JSON shapes of the backend REST API (see docs/chat-api.md).

@Serializable
data class ChatRequest(
    @SerialName("conversation_id") val conversationId: String,
    val message: String,
)

@Serializable
data class ConfirmRequest(
    @SerialName("conversation_id") val conversationId: String,
    @SerialName("confirmation_id") val confirmationId: String,
    val confirmed: Boolean,
)

@Serializable
data class ChatResponse(
    @SerialName("conversation_id") val conversationId: String,
    val message: String,
    val action: Action,
    val data: JsonObject? = null,
    val confirmation: PendingConfirmation? = null,
)

@Serializable
data class Action(val type: String, val status: String)

object ActionStatus {
    const val COMPLETED = "completed"
    const val PENDING = "pending_confirmation"
    const val CLARIFY = "needs_clarification"
    const val CANCELLED = "cancelled"
    const val FAILED = "failed"
}

@Serializable
data class PendingConfirmation(
    @SerialName("confirmation_id") val confirmationId: String,
    @SerialName("expires_at") val expiresAt: String,
    val tool: String,
    val arguments: JsonObject,
    val expense: Expense? = null,
)

@Serializable
data class Expense(
    @SerialName("expense_id") val id: String,
    val date: String,
    val amount: Double,
    val currency: String = "BDT",
    val category: String,
    val description: String,
    @SerialName("payment_method") val paymentMethod: String,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class ExpenseList(val count: Int, val expenses: List<Expense>)

@Serializable
data class CategoryTotal(
    val category: String,
    val total: Double,
    val count: Int,
    val percentage: Double,
)

@Serializable
data class MonthlySummary(
    val year: Int,
    val month: Int,
    val total: Double,
    val count: Int,
    val average: Double,
    val highest: Expense? = null,
    val categories: List<CategoryTotal> = emptyList(),
    val daily: List<DailyTotal> = emptyList(),
)

@Serializable
data class DailyTotal(val date: String, val total: Double)

@Serializable
data class MonthTotal(val month: String, val total: Double, val count: Int)

@Serializable
data class SpendingTrend(val months: List<MonthTotal>)

@Serializable
data class Health(
    val status: String,
    val version: String,
    @SerialName("mcp_server") val mcpServer: String,
    @SerialName("ai_api") val aiApi: String,
)
