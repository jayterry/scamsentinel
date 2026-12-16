package com.example.smsagent.data

import android.content.Context
import org.json.JSONObject
import java.util.UUID

/** 使用者明確提供的資料；空白表示未知。 */
data class UserProfile(
    val userId: String,
    val displayName: String,
    val onboardingCompleted: Boolean,
    val ageBand: String = "",
    val occupation: String = "",
    /** 後端封閉管道，逗號分隔，如 SMS,LINE */
    val primaryApps: String = "",
    val investExp: String = "",
) {
    fun toJson(): JSONObject = JSONObject()
        .put("user_id", userId)
        .put("display_name", displayName)
        .put("age_band", ageBand)
        .put("occupation", occupation)
        .put("primary_apps", primaryApps)
        .put("invest_exp", investExp)

    fun primaryAppsSet(): Set<String> =
        primaryApps.split(',', '，')
            .map { it.trim() }
            .filter { it in CHANNELS }
            .toSet()
            

    companion object {
        val AGE_BANDS = listOf("", "18-24", "25-39", "40-59", "60+")
        val OCCUPATIONS = listOf("" to "未提供",
            "student" to "學生",
            "office" to "上班族",
            "freelance" to "自由業",
            "retired" to "退休",
            "other" to "其他",
        )
        /** 與後端 CHANNELS 對齊；擴充詞表前請勿另行加項。 */
        val CHANNELS = listOf("SMS", "LINE", "Telegram", "Email", "Facebook", "Website")
        val CHANNEL_LABELS = mapOf(
            "SMS" to "簡訊 SMS",
            "LINE" to "LINE",
            "Telegram" to "Telegram",
            "Email" to "電子郵件",
            "Facebook" to "Facebook",
            "Website" to "網頁瀏覽器",
        )

        fun occupationLabel(code: String): String =
            OCCUPATIONS.firstOrNull { it.first == code }?.second ?: code

        fun encodePrimaryApps(selected: Set<String>): String {
            val ordered = CHANNELS.filter { it in selected }
            return ordered.joinToString(",")
        }
    }
}

object UserProfileStore {
    private const val PREFS = "smsagent_user_profile"
    private const val KEY_USER_ID = "user_id"
    private const val KEY_DISPLAY_NAME = "display_name"
    private const val KEY_ONBOARDING = "onboarding_completed"
    private const val KEY_AGE = "age_band"
    private const val KEY_OCC = "occupation"
    private const val KEY_APPS = "primary_apps"
    private const val KEY_INVEST = "invest_exp"

    fun load(context: Context): UserProfile {
        val p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val uid = p.getString(KEY_USER_ID, null)?.trim().orEmpty()
        val name = p.getString(KEY_DISPLAY_NAME, null)?.trim().orEmpty()
        val done = p.getBoolean(KEY_ONBOARDING, false)
        val age = p.getString(KEY_AGE, null)?.trim().orEmpty().ifBlank { "" }
        val occ = p.getString(KEY_OCC, null)?.trim().orEmpty().ifBlank { "" }
        val rawApps = p.getString(KEY_APPS, null)?.trim().orEmpty()
        val apps = UserProfile.encodePrimaryApps(
            rawApps.split(',', '，').map { it.trim() }.filter { it in UserProfile.CHANNELS }.toSet(),
        )
        val invest = p.getString(KEY_INVEST, null)?.trim().orEmpty()
        return UserProfile(
            userId = uid.ifBlank { UUID.randomUUID().toString() },
            displayName = name,
            onboardingCompleted = done && name.isNotBlank(),
            ageBand = if (age in UserProfile.AGE_BANDS) age else "",
            occupation = if (UserProfile.OCCUPATIONS.any { it.first == occ }) occ else "",
            primaryApps = apps,
            investExp = invest,
        )
    }

    fun save(context: Context, profile: UserProfile) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(KEY_USER_ID, profile.userId)
            .putString(KEY_DISPLAY_NAME, profile.displayName.trim())
            .putBoolean(KEY_ONBOARDING, profile.onboardingCompleted)
            .putString(KEY_AGE, profile.ageBand)
            .putString(KEY_OCC, profile.occupation)
            .putString(KEY_APPS, UserProfile.encodePrimaryApps(profile.primaryAppsSet()))
            .putString(KEY_INVEST, profile.investExp.trim())
            .remove("primary_app_packages")
            .apply()
    }

    fun isOnboardingComplete(context: Context): Boolean = load(context).onboardingCompleted
}

