package com.example.smsagent.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.provider.Settings
import android.provider.Telephony
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.example.smsagent.NotificationInbox
import com.example.smsagent.api.ScamSentinelApi
import com.example.smsagent.data.UserProfile
import com.example.smsagent.model.*
import com.example.smsagent.ui.components.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.UUID

private data class SmsRow(val id: Long, val sender: String, val text: String)
private suspend fun loadSms(context: android.content.Context): List<SmsRow> = withContext(Dispatchers.IO) {
    val rows = mutableListOf<SmsRow>()
    context.contentResolver.query(Telephony.Sms.Inbox.CONTENT_URI,
        arrayOf(Telephony.Sms._ID, Telephony.Sms.ADDRESS, Telephony.Sms.BODY), null, null, "${Telephony.Sms.DATE} DESC")?.use { c ->
        while (c.moveToNext() && rows.size < 50) rows.add(SmsRow(c.getLong(0), c.getString(1).orEmpty(), c.getString(2).orEmpty()))
    }
    rows
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatScreen(userProfile: UserProfile, onEditProfile: () -> Unit, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("scamsentinel_mobile", 0) }
    val scope = rememberCoroutineScope()
    var sid by remember { mutableStateOf(prefs.getString("session_id", "").orEmpty()) }
    var detail by remember { mutableStateOf<SessionDetail?>(null) }
    var error by remember { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf(prefs.getString("pending_request", "").orEmpty()) }
    var input by rememberSaveable { mutableStateOf("") }
    var artifact by rememberSaveable { mutableStateOf("") }
    var origin by rememberSaveable { mutableStateOf("manual") }
    var sourcePackage by rememberSaveable { mutableStateOf("") }
    var sender by rememberSaveable { mutableStateOf("") }
    var picker by remember { mutableStateOf("") }
    var sms by remember { mutableStateOf(emptyList<SmsRow>()) }
    var history by remember { mutableStateOf(emptyList<SessionItem>()) }
    var showSteps by rememberSaveable { mutableStateOf(true) }
    val listState = rememberLazyListState()
    val notifs by NotificationInbox.items.collectAsState()
    val busy = sending || detail?.jobs?.any { it.status == "running" } == true
    val ready = detail != null && !busy && pending.isEmpty()
    val conversation = remember(detail) { detail?.conversationItems().orEmpty() }
    LaunchedEffect(sid, conversation.size, detail?.jobs?.lastOrNull()?.events?.size) {
        if (listState.layoutInfo.totalItemsCount > 0)
            listState.animateScrollToItem(listState.layoutInfo.totalItemsCount - 1)
    }

    fun selectSession(id: String) {
        prefs.edit().putString("session_id", id).apply()
        detail = null
        sid = id
    }
    suspend fun refresh() {
        if (sid.isBlank()) selectSession(ScamSentinelApi.createSession())
        detail = ScamSentinelApi.session(sid)
    }
    LaunchedEffect(sid) {
        while (true) {
            try { refresh() } catch (e: CancellationException) { throw e }
            catch (e: Exception) { error = "連線未完成：${e.message}。請確認電腦服務與 USB 連線。" }
            delay(if (detail?.jobs?.any { it.status == "running" } == true) 1500 else 5000)
        }
    }
    fun sendPending() {
        if (sending || pending.isEmpty()) return
        sending = true
        scope.launch {
            try {
                val saved = JSONObject(pending)
                val target = saved.getString("session_id")
                ScamSentinelApi.submit(target, saved.getJSONObject("request"))
                pending = ""
                prefs.edit().remove("pending_request").apply()
                input = ""
                artifact = ""
                sourcePackage = ""
                sender = ""
                origin = "manual"
                if (sid != target) selectSession(target)
                refresh()
                error = ""
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { error = "送出狀態未確認：${e.message}。可重送同一請求，不會重複建立評估。" }
            finally { sending = false }
        }
    }
    fun submit(kind: String, text: String, aid: String = "") {
        if (!ready || text.isBlank()) return
        val request = JSONObject().put("request_id", UUID.randomUUID().toString())
            .put("kind", kind).put("text", text).put("assessment_id", aid)
            .put("input_origin", if (kind == "review") origin else "manual")
            .put("source_package", if (kind == "review") sourcePackage else "")
            .put("sender", if (kind == "review") sender else "")
        pending = JSONObject().put("session_id", sid).put("request", request).toString()
        prefs.edit().putString("pending_request", pending).commit()
        sendPending()
    }
    fun openSms() { scope.launch {
        try { sms = loadSms(context); picker = "sms" }
        catch (e: Exception) { error = "讀取簡訊失敗：${e.message}" }
    } }
    val smsPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (it) openSms() else error = "未允許讀取簡訊；仍可貼上訊息送審。"
    }

    Scaffold(modifier = modifier, topBar = {
        CenterAlignedTopAppBar(title = { Text("ScamSentinel") }, actions = {
            TextButton(enabled = !busy, onClick = onEditProfile) { Text("個人資料") }
        })
    }, bottomBar = {
        Column(Modifier.imePadding()) {
            Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                GeminiSuggestionChip("簡訊", {
                    if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_SMS) == PackageManager.PERMISSION_GRANTED) openSms()
                    else smsPermission.launch(Manifest.permission.READ_SMS)
                }, ready)
                GeminiSuggestionChip("通知", { picker = "notifications" }, ready)
                GeminiSuggestionChip("貼上送審", { artifact = input; origin = "manual"; sourcePackage = ""; sender = ""; picker = "review" }, ready)
                GeminiSuggestionChip("通知權限", { context.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) })
            }
            GeminiInputBar(input, { if (it.length <= 12000) input = it }, { submit("chat", input) }, ready, busy)
        }
    }) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(enabled = !busy && pending.isEmpty(), onClick = { scope.launch {
                    try { history = ScamSentinelApi.sessions(); picker = "history" } catch (e: Exception) { error = e.message.orEmpty() }
                } }) { Text("歷史對話") }
                TextButton(enabled = !busy && pending.isEmpty(), onClick = { scope.launch {
                    try { selectSession(ScamSentinelApi.createSession()) } catch (e: Exception) { error = e.message.orEmpty() }
                } }) { Text("新對話") }
            }
            if (error.isNotBlank()) {
                Text(error, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                TextButton(onClick = { scope.launch {
                    try { refresh(); error = "" } catch (e: Exception) { error = e.message.orEmpty() }
                } }) { Text("重新連線") }
            }
            if (pending.isNotEmpty()) {
                Row {
                    TextButton(enabled = !sending, onClick = { sendPending() }) { Text("確認／重送上次請求") }
                    TextButton(enabled = !sending, onClick = {
                        pending = ""; prefs.edit().remove("pending_request").apply()
                    }) { Text("停止重送") }
                }
            }
            if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            LazyColumn(Modifier.weight(1f), state = listState, contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                if (conversation.isEmpty()) item { GeminiGreeting(userProfile.displayName) }
                items(conversation, key = { row -> when (row) {
                    is ConversationItem.Bubble -> "m:${row.index}"
                    is ConversationItem.RiskCard -> "a:${row.assessment.id}"
                } }) { row -> when (row) {
                    is ConversationItem.Bubble -> MessageBubble(row.message.role, row.message.text)
                    is ConversationItem.RiskCard -> AssessmentCard(row.assessment, ready, row.showText) { submit("answer", it, row.assessment.id) }
                } }
                detail?.jobs?.lastOrNull()?.takeIf { it.status == "running" || it.status == "failed" || it.status == "interrupted" }?.let { job -> item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp)) {
                            Text(statusLabel(job.status), style = MaterialTheme.typography.titleSmall)
                            Text(job.events.lastOrNull() ?: "準備開始", style = MaterialTheme.typography.bodySmall)
                            TextButton(onClick = { showSteps = !showSteps }) { Text(if (showSteps) "收合執行步驟" else "查看執行步驟") }
                            if (showSteps) job.events.forEachIndexed { i, event -> Text("${i + 1}. $event", style = MaterialTheme.typography.bodySmall) }
                            if (job.error.isNotBlank()) Text(job.error, color = MaterialTheme.colorScheme.error)
                        }
                    }
                } }
            }
        }
    }

    if (picker == "review") AlertDialog(onDismissRequest = { picker = "" }, title = { Text("確認送審內容") }, text = {
        Column {
            Text(when(origin) { "notification" -> "通知來源：$sourcePackage"; "sms" -> "簡訊寄件者：$sender"; else -> "手動貼上，來源未知" })
            OutlinedTextField(artifact, { if (it.length <= 12000) artifact = it }, Modifier.fillMaxWidth().heightIn(max = 300.dp), label = { Text("訊息全文") })
            Text("只有按下送審，才會傳送這則訊息。", style = MaterialTheme.typography.bodySmall)
        }
    }, confirmButton = { TextButton(enabled = ready && artifact.isNotBlank(), onClick = { submit("review", artifact); picker = "" }) { Text("送審") } }, dismissButton = { TextButton(onClick = { picker = "" }) { Text("取消") } })

    if (picker in listOf("sms", "notifications", "history")) AlertDialog(onDismissRequest = { picker = "" },
        title = { Text(when(picker) { "sms" -> "選擇簡訊"; "notifications" -> "通知收件匣"; else -> "歷史對話" }) },
        text = { LazyColumn(Modifier.heightIn(max = 450.dp)) {
            if (picker == "sms") {
                if (sms.isEmpty()) item { Text("目前沒有可讀取的簡訊。") }
                items(sms, key = { it.id }) { row -> ListItem(headlineContent = { Text(row.sender) }, supportingContent = { Text(row.text.take(120)) }, modifier = Modifier.clickable {
                    artifact = row.text; sender = row.sender; sourcePackage = ""; origin = "sms"; picker = "review"
                }) }
            }
            if (picker == "notifications") {
                if (notifs.isEmpty()) item { Text("尚無通知。請開啟通知權限，等待新通知進入。") }
                items(notifs, key = { it.key }) { n -> ListItem(headlineContent = { Text(n.packageName) }, supportingContent = { Text(n.content.take(120)) }, modifier = Modifier.clickable {
                    artifact = n.content; sourcePackage = n.packageName; sender = ""; origin = "notification"; picker = "review"
                }) }
            }
            if (picker == "history") items(history, key = { it.id }) { row -> ListItem(headlineContent = { Text(row.title) }, modifier = Modifier.clickable {
                selectSession(row.id); picker = ""
            }) }
        } }, confirmButton = { TextButton(onClick = { picker = "" }) { Text("關閉") } })
}
