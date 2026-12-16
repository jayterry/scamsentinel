package com.example.smsagent

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification

class NotifListener : NotificationListenerService() {

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val n = sbn.notification ?: return
        val extras = n.extras ?: return

        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty()
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString().orEmpty()

        val content = listOf(title, text, bigText)
            .map { it.trim() }
            .filter { it.isNotBlank() }
            .distinct()
            .joinToString("\n")

        if (content.isBlank()) return

        val stableKey = "${sbn.packageName}:${sbn.id}:${sbn.tag ?: ""}"

        val item = NotifItem(
            key = stableKey,
            packageName = sbn.packageName.orEmpty(),
            postTime = sbn.postTime,
            title = title,
            content = content
        )


        NotificationInbox.add(item)
    }
}