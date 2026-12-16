package com.example.smsagent

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Rule
import org.junit.Test
import java.io.File
import android.graphics.Bitmap
import com.example.smsagent.api.ScamSentinelApi
import com.example.smsagent.data.UserProfile
import com.example.smsagent.data.UserProfileStore
import kotlinx.coroutines.runBlocking

/** Opt-in live Ollama smoke; use an isolated backend data directory. */
class MobileLiveTest {
    @get:Rule val compose = createEmptyComposeRule()
    private fun waitText(text: String, timeout: Long = 20000) {
        compose.waitUntil(timeout) { compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }
    }
    @Test fun showSavedLiveResult() {
        org.junit.Assume.assumeTrue(InstrumentationRegistry.getArguments().getString("testMode") == "live")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val session = runBlocking { ScamSentinelApi.sessions().first() }
        val profile = runBlocking { ScamSentinelApi.getProfile(UserProfile("demo", "", true)) }
        UserProfileStore.save(context, profile)
        context.getSharedPreferences("scamsentinel_mobile", 0).edit().putString("session_id", session.id).remove("pending_request").commit()
        ActivityScenario.launch(MainActivity::class.java).use {
            waitText("高風險")
            compose.onNodeWithText("高風險").performScrollTo().assertIsDisplayed()
            val path = File(context.getExternalFilesDir(null), "mobile_live_result.png")
            instrumentation.uiAutomation.takeScreenshot().let { bitmap ->
                path.outputStream().use { out -> bitmap.compress(Bitmap.CompressFormat.PNG, 100, out) }
            }
            android.os.ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand("cp ${path.absolutePath} /data/local/tmp/mobile_live_result.png")).use { stream -> stream.readBytes() }
        }
    }
    @Test fun liveReviewAndScreenshot() {
        org.junit.Assume.assumeTrue(InstrumentationRegistry.getArguments().getString("testMode") == "live")
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        context.getSharedPreferences("smsagent_user_profile", 0).edit().clear().commit()
        context.getSharedPreferences("scamsentinel_mobile", 0).edit().clear().commit()
        ActivityScenario.launch(MainActivity::class.java).use {
            waitText("開始使用")
            compose.onNode(hasSetTextAction()).performTextInput("Demo")
            compose.onNodeWithText("開始使用").performClick()
            waitText("個人資料")
            compose.onNodeWithText("個人資料").performClick()
            waitText("常用管道（可多選）")
            compose.onNodeWithText("LINE").performScrollTo().performClick()
            compose.onNodeWithText("儲存").performScrollTo().performClick()
            waitText("歷史對話")
            compose.waitUntil(20000) { compose.onAllNodes(hasText("通知") and isEnabled()).fetchSemanticsNodes().isNotEmpty() }
            NotificationInbox.add(NotifItem("live-notification", "jp.naver.line.android", 2L, "銀行通知", "您的帳戶即將停用，請立即點擊 https://bank-verify.example 填寫網銀帳號、密碼與簡訊驗證碼以解除限制。"))
            compose.onNodeWithText("通知", useUnmergedTree = true).performClick()
            waitText("jp.naver.line.android")
            compose.onNodeWithText("jp.naver.line.android").performClick()
            waitText("確認送審內容")
            compose.onNodeWithText("送審").performClick()
            waitText("高風險", 240000)
            compose.onNodeWithText("高風險").performScrollTo().assertIsDisplayed()
            instrumentation.uiAutomation.takeScreenshot().let { bitmap ->
                File(context.getExternalFilesDir(null), "mobile_live_result.png").outputStream().use { out -> bitmap.compress(Bitmap.CompressFormat.PNG, 100, out) }
            }
        }
    }
}
