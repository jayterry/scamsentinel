package com.example.smsagent.model

enum class ChatRole { User, Assistant, System }
data class ChatMessage(val role: ChatRole, val text: String, val turnId: String)
data class Axis(val score: Int?, val reason: String, val evidence: List<String>, val unknowns: List<String>)
data class Question(val text: String, val options: List<String>)
data class Assessment(
    val id: String, val status: String, val text: String, val source: String,
    val risk: String, val context: Axis?, val threat: Axis?, val question: Question?,
    val trace: List<String>, val error: String,
)
data class Job(
    val id: String, val status: String, val events: List<String>, val error: String,
    val kind: String, val assessmentId: String, val turnId: String,
)
data class SessionItem(val id: String, val title: String)
data class SessionDetail(val id: String, val messages: List<ChatMessage>, val assessments: List<Assessment>, val jobs: List<Job>)

sealed interface ConversationItem {
    data class Bubble(val index: Int, val message: ChatMessage) : ConversationItem
    data class RiskCard(val assessment: Assessment, val showText: Boolean) : ConversationItem
}

/** Place each saved assessment at the last turn that updated it. */
fun SessionDetail.conversationItems(): List<ConversationItem> {
    val assessmentsById = assessments.associateBy { it.id }
    val lastJobByAssessment = jobs.filter { it.assessmentId in assessmentsById }.associateBy { it.assessmentId }
    val jobsByTurn = jobs.filter { it.turnId.isNotBlank() }.associateBy { it.turnId }
    val shown = mutableSetOf<String>()
    val rows = mutableListOf<ConversationItem>()

    messages.forEachIndexed { index, message ->
        val job = jobsByTurn[message.turnId]
        val assessment = job?.assessmentId?.let(assessmentsById::get)
        val latest = assessment != null && lastJobByAssessment[assessment.id]?.id == job?.id
        if (message.role == ChatRole.Assistant && assessment != null && job != null &&
            (job.kind == "review" || job.kind == "answer")) {
            if (latest) {
                rows += ConversationItem.RiskCard(assessment, showText = job.kind == "answer")
                shown += assessment.id
            }
        } else {
            rows += ConversationItem.Bubble(index, message)
            if (message.role == ChatRole.Assistant && latest && job?.kind == "chat") {
                rows += ConversationItem.RiskCard(assessment!!, showText = true)
                shown += assessment.id
            }
        }
    }
    // Historical assessments from before a turn was linked are still visible.
    assessments.asReversed().filterNot { it.id in shown }.forEach {
        rows += ConversationItem.RiskCard(it, showText = true)
    }
    return rows
}
