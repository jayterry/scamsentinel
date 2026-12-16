package com.example.smsagent

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Rule
import org.junit.Test

/** Run only against scripts/mobile_ui_fixture.py and an isolated emulator. */
class MobileFlowTest {
    @get:Rule val compose = createEmptyComposeRule()
    private fun waitText(text: String) {
        compose.waitUntil(20000) { compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }
    }
    @Test fun notificationReviewAnswerAndRestore() {
        org.junit.Assume.assumeTrue(InstrumentationRegistry.getArguments().getString("testMode") == "fixture")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        context.getSharedPreferences("smsagent_user_profile", 0).edit().clear().commit()
        context.getSharedPreferences("scamsentinel_mobile", 0).edit().clear().commit()
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            waitText("開始使用")
            compose.onNode(hasSetTextAction()).performTextInput("Demo tester")
            compose.onNodeWithText("開始使用").performClick()
            waitText("歷史對話")
            compose.waitUntil(20000) { compose.onAllNodes(hasText("通知") and isEnabled()).fetchSemanticsNodes().isNotEmpty() }
            NotificationInbox.add(NotifItem("fixture-notification", "jp.naver.line.android", 1L, "測試通知", "請提供驗證碼"))
            compose.onNodeWithText("通知", useUnmergedTree = true).performClick()
            waitText("jp.naver.line.android")
            compose.onNodeWithText("jp.naver.line.android").performClick()
            waitText("確認送審內容")
            compose.onNodeWithText("送審").performClick()
            waitText("等待補充")
            compose.onNodeWithText("是，我主動要求").performScrollTo().performClick()
            waitText("高風險")
            compose.onNodeWithText("8 / 10").assertExists()
            compose.onNodeWithText("2 / 10").assertExists()
            scenario.recreate()
            waitText("高風險")
            compose.onNodeWithText("查看依據與步驟").performScrollTo().performClick()
            compose.onNodeWithText("執行步驟").assertExists()
            compose.onNodeWithText("新對話").performClick()
            waitText("你好，Demo tester")
            compose.onNodeWithText("歷史對話").performClick()
            compose.onNodeWithText("送審：請提供驗證碼", substring = true).performClick()
            waitText("高風險")
        }
    }
}
