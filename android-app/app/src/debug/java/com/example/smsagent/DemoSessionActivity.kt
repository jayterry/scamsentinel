package com.example.smsagent

import android.content.Intent
import android.os.Bundle
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import com.example.smsagent.api.ScamSentinelApi
import com.example.smsagent.data.UserProfileStore
import kotlinx.coroutines.launch

/** Debug-only operator entry point. Server validates the session before local selection changes. */
class DemoSessionActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val label = TextView(this).apply { text = "正在切換展示對話…"; setPadding(32, 80, 32, 32) }
        setContentView(label)
        val token = intent.getStringExtra("request_token").orEmpty()
        val sid = intent.getStringExtra("session_id").orEmpty()
        val status = getSharedPreferences("demo_control", 0)
        status.edit().clear().putString("request_token", token).commit()
        lifecycleScope.launch {
            try {
                require(sid.matches(Regex("[a-f0-9]{32}"))) { "展示對話 ID 不正確" }
                val prefs = getSharedPreferences("scamsentinel_mobile", 0)
                require(prefs.getString("pending_request", "").isNullOrEmpty()) { "手機還有待確認請求，請先完成或停止重送。" }
                val detail = ScamSentinelApi.session(sid)
                require(detail.jobs.none { it.status == "running" }) { "此對話仍有工作進行中。" }
                val profile = ScamSentinelApi.getProfile(UserProfileStore.load(this@DemoSessionActivity))
                UserProfileStore.save(this@DemoSessionActivity, profile.copy(onboardingCompleted = profile.displayName.isNotBlank()))
                prefs.edit().putString("session_id", sid).commit()
                status.edit().putString("session_id", sid).commit()
                startActivity(Intent(this@DemoSessionActivity, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
                finish()
            } catch (error: Exception) {
                label.text = "未切換：${error.message}"
                status.edit().putString("error", error.message ?: "切換失敗").commit()
            }
        }
    }
}
