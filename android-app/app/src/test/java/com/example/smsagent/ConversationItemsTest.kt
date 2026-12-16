package com.example.smsagent

import com.example.smsagent.model.*
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ConversationItemsTest {
    private fun assessment(id: String) = Assessment(id, "completed", "訊息全文", "", "高", null, null, null, emptyList(), "")
    private fun job(id: String, kind: String, aid: String, turn: String) = Job(id, "finished", emptyList(), "", kind, aid, turn)

    @Test fun reviewAndAnswerKeepOneCardAtLatestTurn() {
        val detail = SessionDetail("s", listOf(
            ChatMessage(ChatRole.User, "送審：訊息全文", "review"),
            ChatMessage(ChatRole.Assistant, "舊報告", "review"),
            ChatMessage(ChatRole.User, "補充：沒有訂購", "answer"),
            ChatMessage(ChatRole.Assistant, "新報告", "answer"),
        ), listOf(assessment("a")), listOf(job("review", "review", "a", "review"), job("answer", "answer", "a", "answer")))

        val rows = detail.conversationItems()
        assertEquals(3, rows.size)
        assertEquals("送審：訊息全文", (rows[0] as ConversationItem.Bubble).message.text)
        assertEquals("補充：沒有訂購", (rows[1] as ConversationItem.Bubble).message.text)
        assertEquals("a", (rows[2] as ConversationItem.RiskCard).assessment.id)
        assertTrue((rows[2] as ConversationItem.RiskCard).showText)
    }

    @Test fun caiDelegatedAssessmentFollowsAssistantReply() {
        val detail = SessionDetail("s", listOf(
            ChatMessage(ChatRole.User, "這是詐騙嗎？", "turn"),
            ChatMessage(ChatRole.Assistant, "我查了這則訊息", "turn"),
        ), listOf(assessment("a")), listOf(job("job", "chat", "a", "turn")))

        val rows = detail.conversationItems()
        assertEquals(3, rows.size)
        assertEquals("我查了這則訊息", (rows[1] as ConversationItem.Bubble).message.text)
        assertEquals("a", (rows[2] as ConversationItem.RiskCard).assessment.id)
    }

    @Test fun unlinkedSavedAssessmentRemainsVisible() {
        val detail = SessionDetail("s", emptyList(), listOf(assessment("old")), emptyList())
        assertEquals("old", (detail.conversationItems().single() as ConversationItem.RiskCard).assessment.id)
    }
}
