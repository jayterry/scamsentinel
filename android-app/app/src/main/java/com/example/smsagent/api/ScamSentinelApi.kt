package com.example.smsagent.api

import com.example.smsagent.data.UserProfile
import com.example.smsagent.model.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/** Single-user demo through USB adb reverse tcp:8787 tcp:8787. */
object ScamSentinelApi {
    private const val BASE = "http://127.0.0.1:8787"
    private val http = OkHttpClient.Builder().connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS).build()
    private suspend fun request(path: String, method: String = "GET", data: JSONObject? = null): String =
        withContext(Dispatchers.IO) {
            val body = data?.toString()?.toRequestBody("application/json; charset=utf-8".toMediaType())
            http.newCall(Request.Builder().url(BASE + path).method(method, body).build()).execute().use {
                val raw = it.body?.string().orEmpty()
                if (!it.isSuccessful) error("HTTP ${it.code}：$raw")
                raw
            }
        }
    suspend fun sessions(): List<SessionItem> {
        val array = JSONArray(request("/v1/sessions"))
        return (0 until array.length()).map { array.getJSONObject(it).let { row -> SessionItem(row.getString("id"), row.getString("title")) } }
    }
    suspend fun createSession(): String = JSONObject(request("/v1/sessions", "POST", JSONObject())).getString("id")
    suspend fun session(id: String): SessionDetail = parseSession(JSONObject(request("/v1/sessions/$id")))
    suspend fun submit(id: String, data: JSONObject) { request("/v1/sessions/$id/jobs", "POST", data) }
    suspend fun putProfile(profile: UserProfile): Result<Unit> = runCatching {
        val body = profile.toJson().apply { remove("user_id") }
        request("/v1/profile", "PUT", body)
        Unit
    }
    suspend fun getProfile(base: UserProfile): UserProfile {
        val row = JSONObject(request("/v1/profile"))
        return base.copy(displayName = row.optString("display_name"), ageBand = row.optString("age_band"),
            occupation = row.optString("occupation"), primaryApps = row.optString("primary_apps"), investExp = row.optString("invest_exp"))
    }
    private fun strings(row: JSONObject, key: String): List<String> = row.optJSONArray(key)?.let { a ->
        (0 until a.length()).map { a.getString(it) }
    } ?: emptyList()
    private fun axis(row: JSONObject?): Axis? = row?.let {
        Axis(if (it.isNull("score")) null else it.getInt("score"), it.getString("reason"), strings(it, "evidence"), strings(it, "unknowns"))
    }
    private fun assessment(row: JSONObject): Assessment = Assessment(
        row.getString("id"), row.getString("status"), row.getString("text"), row.optString("source_package").ifBlank { row.optString("sender") },
        if (row.isNull("risk")) "" else row.getString("risk"), axis(row.optJSONObject("context")), axis(row.optJSONObject("threat")),
        row.optJSONObject("question")?.let { Question(it.getString("text"), strings(it, "options")) },
        strings(row, "trace"), row.optString("error"),
    )
    private fun parseSession(root: JSONObject): SessionDetail {
        val session = root.getJSONObject("session")
        val messages = session.getJSONArray("messages")
        val assessments = root.getJSONArray("assessments")
        val jobs = root.getJSONArray("jobs")
        return SessionDetail(session.getString("id"),
            (0 until messages.length()).map { messages.getJSONObject(it).let { r ->
                ChatMessage(if (r.getString("role") == "user") ChatRole.User else ChatRole.Assistant,
                    r.getString("content"), r.optString("turn_id")) } },
            (0 until assessments.length()).map { assessment(assessments.getJSONObject(it)) },
            (0 until jobs.length()).map { jobs.getJSONObject(it).let { r ->
                val kind = r.optString("kind")
                val id = r.getString("id")
                Job(id, r.getString("status"), strings(r, "events"), r.optString("error"), kind,
                    r.optString("assessment_id"), r.optString("turn_id").ifBlank { if (kind == "chat") "" else id })
            } })
    }
}
