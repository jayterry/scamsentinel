package com.example.smsagent.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.unit.dp
import com.example.smsagent.model.Assessment
import com.example.smsagent.model.Axis

fun statusLabel(status: String) = when (status) {
    "running" -> "分析中"
    "needs_input" -> "等待補充"
    "completed" -> "評估完成"
    "insufficient_context" -> "資訊不足，尚無完整結論"
    "unavailable" -> "評估未完成"
    "finished" -> "執行結束"
    "interrupted" -> "執行中斷"
    "failed" -> "執行失敗"
    else -> status
}

@Composable
private fun AxisSummary(title: String, axis: Axis?, modifier: Modifier = Modifier) {
    Surface(modifier, shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surfaceContainerHigh) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.labelLarge)
            Text(axis?.score?.let { "$it / 10" } ?: "尚無分數", style = MaterialTheme.typography.headlineSmall)
            Text(axis?.reason ?: "尚未取得評估", style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
fun AssessmentCard(a: Assessment, enabled: Boolean, showText: Boolean = true, onAnswer: (String) -> Unit) {
    var expanded by rememberSaveable(a.id) { mutableStateOf(false) }
    var answer by rememberSaveable(a.id) { mutableStateOf("") }
    val light = MaterialTheme.colorScheme.surface.luminance() > 0.5f
    val color = when(a.risk) {
        "高" -> if (light) Color(0xFFB3261E) else Color(0xFFFF8A80)
        "中" -> if (light) Color(0xFF8A4F00) else Color(0xFFFFCF70)
        "低" -> if (light) Color(0xFF146C2E) else Color(0xFF81C995)
        else -> MaterialTheme.colorScheme.primary
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(statusLabel(a.status), style = MaterialTheme.typography.labelLarge)
            Text(if (a.risk.isBlank()) "最終風險待確認" else "${a.risk}風險", style = MaterialTheme.typography.headlineMedium, color = color)
            if (showText) Text(a.text, style = MaterialTheme.typography.bodyMedium)
            if (a.source.isNotBlank()) Text("來源：${a.source}", style = MaterialTheme.typography.labelSmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                AxisSummary("訊息威脅", a.threat, Modifier.weight(1f))
                AxisSummary("個人情境", a.context, Modifier.weight(1f))
            }
            Text("最終等級由兩軸風險矩陣決定；分數不是詐騙機率。", style = MaterialTheme.typography.bodySmall)
            a.question?.takeIf { a.status == "needs_input" }?.let { question ->
                HorizontalDivider()
                Text(question.text, style = MaterialTheme.typography.titleMedium)
                question.options.forEach { option ->
                    OutlinedButton(onClick = { onAnswer(option) }, enabled = enabled, modifier = Modifier.fillMaxWidth()) { Text(option) }
                }
                OutlinedTextField(answer, { if (it.length <= 2000) answer = it }, label = { Text("或自行補充") }, enabled = enabled, modifier = Modifier.fillMaxWidth())
                Button(onClick = { onAnswer(answer) }, enabled = enabled && answer.isNotBlank()) { Text("送出補充") }
            }
            if (a.error.isNotBlank()) Text("未完成原因：${a.error}", color = MaterialTheme.colorScheme.error)
            TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "收合依據與步驟" else "查看依據與步驟") }
            if (expanded) {
                Text("判斷依據", style = MaterialTheme.typography.titleSmall)
                a.threat?.evidence?.forEach { Text("• $it") }
                a.context?.evidence?.forEach { Text("情境依據：$it") }
                (a.context?.unknowns.orEmpty() + a.threat?.unknowns.orEmpty()).forEach { Text("待確認：$it") }
                Text("執行步驟", style = MaterialTheme.typography.titleSmall)
                a.trace.forEachIndexed { i, step -> Text("${i + 1}. $step", style = MaterialTheme.typography.bodySmall) }
            }
            Text("目前比對案例為模擬資料", style = MaterialTheme.typography.labelSmall)
        }
    }
}
