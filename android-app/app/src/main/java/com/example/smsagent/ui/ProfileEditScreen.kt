package com.example.smsagent.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.example.smsagent.R
import com.example.smsagent.api.ScamSentinelApi
import com.example.smsagent.data.UserProfile
import com.example.smsagent.data.UserProfileStore
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ProfileEditScreen(
    initial: UserProfile,
    onSaved: (UserProfile) -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf(initial.displayName) }
    var ageBand by remember { mutableStateOf(initial.ageBand) }
    var occupation by remember { mutableStateOf(initial.occupation) }
    var selectedChannels by remember { mutableStateOf(initial.primaryAppsSet().toMutableSet()) }
    var investExp by remember { mutableStateOf(initial.investExp) }
    var ageExpanded by remember { mutableStateOf(false) }
    var occExpanded by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var saving by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }

    LaunchedEffect(Unit) {
        try {
            val saved = ScamSentinelApi.getProfile(initial)
            name = saved.displayName
            ageBand = saved.ageBand
            occupation = saved.occupation
            selectedChannels = saved.primaryAppsSet().toMutableSet()
            investExp = saved.investExp
        } catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: Exception) { status = "無法讀取伺服器資料：${e.message}" }
        finally { loading = false }
    }

    if (loading) { Text("讀取個人資料中…", modifier = modifier.padding(24.dp)); return }

    val fieldColors = TextFieldDefaults.colors(
        focusedContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
        unfocusedContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
        focusedIndicatorColor = Color.Transparent,
        unfocusedIndicatorColor = Color.Transparent,
    )

    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = { Text("風險檔案") },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
            )
        },
    ) { pad ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(pad)
                .verticalScroll(rememberScrollState())
                .padding(24.dp),
        ) {
            Text(
                "本機帳戶 · ${initial.userId.take(8)}…",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(8.dp))
            Text(
                stringResource(R.string.profile_persona_hint),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(20.dp))
            TextField(
                value = name,
                onValueChange = { name = it },
                placeholder = { Text("顯示名稱") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(28.dp),
                colors = fieldColors,
            )
            Spacer(Modifier.height(12.dp))
            ExposedDropdownMenuBox(
                expanded = ageExpanded,
                onExpandedChange = { ageExpanded = it },
            ) {
                TextField(
                    value = ageBand.ifBlank { "未提供" },
                    onValueChange = {},
                    readOnly = true,
                    label = { Text("年齡帶") },
                    trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = ageExpanded) },
                    modifier = Modifier
                        .menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable)
                        .fillMaxWidth(),
                    shape = RoundedCornerShape(28.dp),
                    colors = fieldColors,
                )
                ExposedDropdownMenu(
                    expanded = ageExpanded,
                    onDismissRequest = { ageExpanded = false },
                ) {
                    UserProfile.AGE_BANDS.forEach { opt ->
                        DropdownMenuItem(
                            text = { Text(opt.ifBlank { "未提供" }) },
                            onClick = {
                                ageBand = opt
                                ageExpanded = false
                            },
                        )
                    }
                }
            }
            Spacer(Modifier.height(12.dp))
            ExposedDropdownMenuBox(
                expanded = occExpanded,
                onExpandedChange = { occExpanded = it },
            ) {
                TextField(
                    value = UserProfile.occupationLabel(occupation),
                    onValueChange = {},
                    readOnly = true,
                    label = { Text("職業") },
                    trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = occExpanded) },
                    modifier = Modifier
                        .menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable)
                        .fillMaxWidth(),
                    shape = RoundedCornerShape(28.dp),
                    colors = fieldColors,
                )
                ExposedDropdownMenu(
                    expanded = occExpanded,
                    onDismissRequest = { occExpanded = false },
                ) {
                    UserProfile.OCCUPATIONS.forEach { (code, label) ->
                        DropdownMenuItem(
                            text = { Text(label) },
                            onClick = {
                                occupation = code
                                occExpanded = false
                            },
                        )
                    }
                }
            }
            Spacer(Modifier.height(16.dp))
            Text("常用管道（可多選）", style = MaterialTheme.typography.titleSmall)
            Text(
                "請勾選實際常用的管道；未選表示尚未提供。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(8.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                UserProfile.CHANNELS.forEach { ch ->
                    val selected = ch in selectedChannels
                    FilterChip(
                        selected = selected,
                        onClick = {
                            val next = selectedChannels.toMutableSet()
                            if (selected) {
                                next.remove(ch)
                            } else {
                                next.add(ch)
                            }
                            selectedChannels = next
                        },
                        label = {
                            Text(UserProfile.CHANNEL_LABELS[ch] ?: ch)
                        },
                    )
                }
            }
            Spacer(Modifier.height(12.dp))
            TextField(
                value = investExp,
                onValueChange = { investExp = it },
                label = { Text("投資經驗（選填）") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(28.dp),
                colors = fieldColors,
            )
            Spacer(Modifier.height(8.dp))
            Text(
                stringResource(R.string.profile_assistant_hint),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (status.isNotBlank()) {
                Spacer(Modifier.height(8.dp))
                Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            }
            Spacer(Modifier.height(24.dp))
            Button(
                onClick = {
                    val trimmed = name.trim()
                    if (trimmed.isEmpty() || saving) return@Button
                    val updated = initial.copy(
                        displayName = trimmed,
                        onboardingCompleted = true,
                        ageBand = ageBand,
                        occupation = occupation,
                        primaryApps = UserProfile.encodePrimaryApps(selectedChannels),
                        investExp = investExp.trim(),
                    )
                    saving = true
                    status = ""
                    scope.launch {
                        ScamSentinelApi.putProfile(updated)
                            .onSuccess {
                                UserProfileStore.save(context, updated)
                                onSaved(updated)
                            }
                            .onFailure {
                                status = "尚未儲存，請確認連線後重試：${it.message}"
                            }
                        saving = false
                    }
                },
                enabled = name.trim().isNotEmpty() && !saving,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(28.dp),
            ) {
                Text(if (saving) "儲存中…" else "儲存")
            }
        }
    }
}

