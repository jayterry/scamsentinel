package com.example.smsagent

data class NotifItem(
    val key: String,
    val packageName: String,
    val postTime: Long,
    val title: String,
    val content: String,
)   