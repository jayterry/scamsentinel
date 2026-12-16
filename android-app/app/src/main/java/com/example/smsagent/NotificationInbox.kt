package com.example.smsagent

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

object NotificationInbox {
    private val _items = MutableStateFlow<List<NotifItem>>(emptyList())
    val items = _items.asStateFlow()

    fun add(item: NotifItem) {
        fun norm(s: String): String {
            // 避免同一則通知因為換行/多空白導致內容不完全相等
            return s
                .trim()
                .replace(Regex("\\s+"), " ")
                .lowercase()
        }

        val itemNorm = norm(item.content)

        val dedup = _items.value.filterNot {
            it.key == item.key ||
                (
                    it.packageName == item.packageName &&
                        norm(it.content) == itemNorm
                    )
        }
        _items.value = (listOf(item) + dedup).take(100)
    }

    fun clear() {
        _items.value = emptyList()
    }
}