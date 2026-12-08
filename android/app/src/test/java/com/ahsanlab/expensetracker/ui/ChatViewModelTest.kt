package com.ahsanlab.expensetracker.ui

import com.ahsanlab.expensetracker.data.Action
import com.ahsanlab.expensetracker.data.ActionStatus
import com.ahsanlab.expensetracker.data.ApiException
import com.ahsanlab.expensetracker.data.ChatResponse
import com.ahsanlab.expensetracker.data.ConversationSession
import com.ahsanlab.expensetracker.data.Expense
import com.ahsanlab.expensetracker.data.ExpenseList
import com.ahsanlab.expensetracker.data.ExpenseRepository
import com.ahsanlab.expensetracker.data.Health
import com.ahsanlab.expensetracker.data.MonthlySummary
import com.ahsanlab.expensetracker.data.PendingConfirmation
import com.ahsanlab.expensetracker.data.SpendingTrend
import com.ahsanlab.expensetracker.di.NetworkModule
import com.ahsanlab.expensetracker.ui.chat.ChatViewModel
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.jsonObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private val LUNCH = Expense("EXP-004", "2026-12-08", 500.0, "BDT", "Food", "Lunch", "Cash")

/** Answers chat/confirm calls from a queue; records what it was asked. */
private class FakeRepository : ExpenseRepository {
    val replies = ArrayDeque<Result<ChatResponse>>()
    val sent = mutableListOf<String>()
    var gate: CompletableDeferred<Unit>? = null

    override suspend fun chat(conversationId: String, message: String): ChatResponse {
        sent += "chat:$conversationId:$message"
        gate?.await()
        return replies.removeFirst().getOrThrow()
    }

    override suspend fun confirm(conversationId: String, confirmationId: String, confirmed: Boolean): ChatResponse {
        sent += "confirm:$confirmationId:$confirmed"
        return replies.removeFirst().getOrThrow()
    }

    override suspend fun expenses(limit: Int) = ExpenseList(0, emptyList())
    override suspend fun expense(id: String) = LUNCH
    override suspend fun monthlySummary(year: Int, month: Int) = MonthlySummary(year, month, 0.0, 0, 0.0)
    override suspend fun trend(months: Int) = SpendingTrend(emptyList())
    override suspend fun health() = Health("ok", "0.1.0", "ok", "ok")
}

@OptIn(ExperimentalCoroutinesApi::class)
class ChatViewModelTest {
    private val json: Json = NetworkModule.provideJson()
    private val repository = FakeRepository()
    private val session = ConversationSession()

    @Before
    fun setUp() = Dispatchers.setMain(StandardTestDispatcher())

    @After
    fun tearDown() = Dispatchers.resetMain()

    private fun reply(
        status: String,
        message: String,
        data: JsonObject? = null,
        confirmation: PendingConfirmation? = null,
    ) = Result.success(ChatResponse("c", message, Action("delete_expense", status), data, confirmation))

    private fun expenseJson(e: Expense) = json.encodeToJsonElement(e).jsonObject

    @Test
    fun sendShowsUserMessageThenReplyWithCard() = runTest {
        repository.replies += reply(ActionStatus.COMPLETED, "Added Lunch", expenseJson(LUNCH))
        val vm = ChatViewModel(repository, session, json)

        vm.send("  Add 500 taka for lunch  ")
        assertTrue(vm.state.value.isSending)
        advanceUntilIdle()

        val messages = vm.state.value.messages
        assertEquals(listOf(true, false), messages.map { it.fromUser })
        assertEquals("Add 500 taka for lunch", messages[0].text)
        assertEquals("Added Lunch", messages[1].text)
        assertEquals(listOf(LUNCH), messages[1].expenses)
        assertFalse(vm.state.value.isSending)
        assertEquals("chat:${session.id.value}:Add 500 taka for lunch", repository.sent.single())
    }

    @Test
    fun blankMessagesAndDoubleSendsAreIgnored() = runTest {
        repository.replies += reply(ActionStatus.COMPLETED, "ok")
        val vm = ChatViewModel(repository, session, json)
        vm.send("   ")
        vm.send("first")
        vm.send("second while busy")
        advanceUntilIdle()
        assertEquals(1, repository.sent.size)
    }

    @Test
    fun confirmingRemovesTheButtonsAndShowsTheResult() = runTest {
        val pending = PendingConfirmation("conf_1", "2026-12-08T09:10:00Z", "delete_expense", JsonObject(emptyMap()), LUNCH)
        repository.replies += reply(ActionStatus.PENDING, "Delete EXP-004?", expenseJson(LUNCH), pending)
        repository.replies += reply(ActionStatus.COMPLETED, "Deleted EXP-004")
        val vm = ChatViewModel(repository, session, json)

        vm.send("delete lunch")
        advanceUntilIdle()
        val question = vm.state.value.messages.last()
        assertNotNull(question.confirmation)

        vm.answer(question.id, confirmed = true)
        advanceUntilIdle()

        val messages = vm.state.value.messages
        assertNull(messages[1].confirmation)
        assertEquals("Deleted EXP-004", messages.last().text)
        assertEquals("confirm:conf_1:true", repository.sent.last())
    }

    @Test
    fun failedConfirmationKeepsTheButtonsForARetry() = runTest {
        val pending = PendingConfirmation("conf_2", "2026-12-08T09:10:00Z", "delete_expense", JsonObject(emptyMap()))
        repository.replies += reply(ActionStatus.PENDING, "Delete?", confirmation = pending)
        repository.replies += Result.failure(ApiException("Can't reach the expense server.", "network"))
        val vm = ChatViewModel(repository, session, json)

        vm.send("delete it")
        advanceUntilIdle()
        val question = vm.state.value.messages.last()
        vm.answer(question.id, confirmed = true)
        advanceUntilIdle()

        val messages = vm.state.value.messages
        assertNotNull(messages[1].confirmation)
        assertTrue(messages.last().isError)
        assertEquals("Can't reach the expense server.", messages.last().text)
    }

    @Test
    fun failedActionIsShownAsAnError() = runTest {
        repository.replies += reply(ActionStatus.FAILED, "I couldn't do that: amount must be greater than 0.")
        val vm = ChatViewModel(repository, session, json)
        vm.send("add -5")
        advanceUntilIdle()
        assertTrue(vm.state.value.messages.last().isError)
    }

    @Test
    fun newConversationClearsTheChat() = runTest {
        repository.replies += reply(ActionStatus.COMPLETED, "ok")
        val vm = ChatViewModel(repository, session, json)
        vm.send("hello")
        advanceUntilIdle()
        val oldId = session.id.value

        session.startNew()
        advanceUntilIdle()

        assertTrue(vm.state.value.messages.isEmpty())
        assertTrue(oldId != session.id.value)
    }

    @Test
    fun replyFromAnOldConversationIsIgnored() = runTest {
        repository.replies += reply(ActionStatus.COMPLETED, "late reply")
        repository.gate = CompletableDeferred()
        val vm = ChatViewModel(repository, session, json)
        runCurrent()

        vm.send("hello")
        runCurrent()
        session.startNew()
        runCurrent()
        repository.gate!!.complete(Unit)
        advanceUntilIdle()

        assertTrue(vm.state.value.messages.isEmpty())
        assertFalse(vm.state.value.isSending)
    }
}
