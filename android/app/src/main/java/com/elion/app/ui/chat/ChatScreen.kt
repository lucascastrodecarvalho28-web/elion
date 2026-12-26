package com.elion.app.ui.chat

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.elion.app.R
import com.elion.app.ui.mascot.ElionMascot
import com.elion.app.ui.mascot.MascotState
import com.elion.app.ui.mascot.deriveMascotState
import com.elion.app.ui.mascot.rememberIsLifecycleResumed
import com.elion.app.ui.mascot.rememberSystemAnimationsEnabled

private val UserBubbleShape = RoundedCornerShape(
    topStart = 16.dp,
    topEnd = 16.dp,
    bottomStart = 16.dp,
    bottomEnd = 4.dp,
)

private val AssistantBubbleShape = RoundedCornerShape(
    topStart = 16.dp,
    topEnd = 16.dp,
    bottomStart = 4.dp,
    bottomEnd = 16.dp,
)

@Composable
fun ChatScreen(
    state: ChatUiState,
    onInputChanged: (String) -> Unit,
    onSend: () -> Unit,
    onResend: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val mascotState = deriveMascotState(state)
    val statusText = stringResource(mascotStatusStringRes(mascotState))
    val animationsEnabled = rememberSystemAnimationsEnabled()
    val isResumed = rememberIsLifecycleResumed()
    val listState = rememberLazyListState()
    val bottomThresholdPx = with(LocalDensity.current) { 48.dp.roundToPx() }

    var previousMessageCount by remember { mutableIntStateOf(state.messages.size) }
    var wasNearBottom by remember { mutableStateOf(true) }

    LaunchedEffect(listState, bottomThresholdPx) {
        snapshotFlow {
            val layoutInfo = listState.layoutInfo
            val lastVisible = layoutInfo.visibleItemsInfo.lastOrNull()
            Triple(
                layoutInfo.totalItemsCount,
                isListNearBottom(
                    totalItemsCount = layoutInfo.totalItemsCount,
                    lastVisibleIndex = lastVisible?.index ?: -1,
                    lastVisibleEndOffset = if (lastVisible != null) lastVisible.offset + lastVisible.size else 0,
                    viewportEndOffset = layoutInfo.viewportEndOffset,
                    canScrollForward = listState.canScrollForward,
                    bottomThresholdPx = bottomThresholdPx,
                ),
                previousMessageCount,
            )
        }.collect { (totalItemsCount, nearBottom, settledCount) ->
            // Só atualiza a proximidade para o conjunto já estabilizado (antes de nova inserção).
            if (totalItemsCount == settledCount) {
                wasNearBottom = nearBottom
            }
        }
    }

    LaunchedEffect(state.messages.size, state.messages.lastOrNull()?.id) {
        val currentCount = state.messages.size
        val shouldScroll = shouldAutoScrollOnNewMessages(
            previousMessageCount = previousMessageCount,
            messages = state.messages,
            wasNearBottom = wasNearBottom,
        )
        when {
            currentCount == 0 -> {
                previousMessageCount = 0
                wasNearBottom = true
            }
            shouldScroll -> {
                previousMessageCount = currentCount
                wasNearBottom = true
                listState.requestScrollToItem(currentCount - 1)
            }
            else -> {
                previousMessageCount = currentCount
            }
        }
    }

    val userSenderLabel = stringResource(R.string.chat_sender_user)
    val assistantSenderLabel = stringResource(R.string.chat_sender_assistant)

    Column(
        modifier = modifier
            .fillMaxSize()
            .safeDrawingPadding()
            .padding(horizontal = 16.dp, vertical = 12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            ElionMascot(
                state = mascotState,
                size = 40.dp,
                contentDescription = null,
                animationsEnabled = animationsEnabled,
                isResumed = isResumed,
            )
            Spacer(modifier = Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = stringResource(R.string.chat_title),
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Text(
                    text = statusText,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (mascotState == MascotState.ERROR) {
                        MaterialTheme.colorScheme.error
                    } else {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    },
                )
            }
        }
        Spacer(modifier = Modifier.height(8.dp))
        HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.25f))

        if (state.messages.isEmpty()) {
            Column(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .padding(horizontal = 24.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                ElionMascot(
                    state = mascotState,
                    size = 72.dp,
                    contentDescription = null,
                    animationsEnabled = false,
                    isResumed = false,
                )
                Spacer(modifier = Modifier.height(12.dp))
                Text(
                    text = stringResource(R.string.chat_empty_message),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        } else {
            LazyColumn(
                state = listState,
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                contentPadding = PaddingValues(vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(state.messages, key = { it.id }) { message ->
                    val alignment = if (message.fromUser) Alignment.CenterEnd else Alignment.CenterStart
                    val bubbleColor = if (message.fromUser) {
                        MaterialTheme.colorScheme.primaryContainer
                    } else {
                        MaterialTheme.colorScheme.surfaceVariant
                    }
                    val contentColor = if (message.fromUser) {
                        MaterialTheme.colorScheme.onPrimaryContainer
                    } else {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    }
                    val bubbleShape = if (message.fromUser) UserBubbleShape else AssistantBubbleShape
                    val senderLabel = if (message.fromUser) userSenderLabel else assistantSenderLabel
                    val accessibleMessage = stringResource(
                        R.string.chat_message_accessibility,
                        senderLabel,
                        message.text,
                    )

                    Box(
                        modifier = Modifier.fillMaxWidth(),
                        contentAlignment = alignment,
                    ) {
                        Surface(
                            color = bubbleColor,
                            contentColor = contentColor,
                            shape = bubbleShape,
                            modifier = Modifier
                                .widthIn(max = 300.dp)
                                .clearAndSetSemantics {
                                    contentDescription = accessibleMessage
                                },
                        ) {
                            Text(
                                text = message.text,
                                style = MaterialTheme.typography.bodyMedium,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                            )
                        }
                    }
                }
            }
        }

        if (state.errorMessage != null) {
            Surface(
                color = MaterialTheme.colorScheme.errorContainer,
                contentColor = MaterialTheme.colorScheme.onErrorContainer,
                shape = MaterialTheme.shapes.small,
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics { liveRegion = LiveRegionMode.Polite },
            ) {
                Text(
                    text = state.errorMessage,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                )
            }
            Spacer(modifier = Modifier.height(8.dp))
        }

        OutlinedTextField(
            value = state.input,
            onValueChange = onInputChanged,
            modifier = Modifier.fillMaxWidth(),
            enabled = !state.isLoading && !state.unauthenticated,
            label = { Text(text = stringResource(R.string.chat_input_label)) },
            singleLine = false,
            maxLines = 4,
            isError = state.errorMessage != null,
        )
        Spacer(modifier = Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Button(
                onClick = onSend,
                enabled = !state.isLoading && !state.unauthenticated,
                modifier = Modifier.weight(1f),
            ) {
                Text(text = stringResource(R.string.chat_send_button))
            }
            if (state.canResend) {
                OutlinedButton(
                    onClick = onResend,
                    enabled = !state.isLoading && !state.unauthenticated,
                    modifier = Modifier.weight(1f),
                ) {
                    Text(text = stringResource(R.string.chat_resend_button))
                }
            }
        }
    }
}

internal fun mascotStatusStringRes(state: MascotState): Int = when (state) {
    MascotState.IDLE -> R.string.chat_status_idle
    MascotState.SENDING -> R.string.chat_status_sending
    MascotState.REPLIED -> R.string.chat_status_replied
    MascotState.ERROR -> R.string.chat_status_error
}

internal fun shouldAutoScrollOnNewMessages(
    previousMessageCount: Int,
    messages: List<ChatMessage>,
    wasNearBottom: Boolean,
): Boolean {
    val currentMessageCount = messages.size
    if (currentMessageCount <= 0 || currentMessageCount <= previousMessageCount) {
        return false
    }
    if (wasNearBottom) return true
    val startIndex = previousMessageCount.coerceIn(0, currentMessageCount)
    return messages.subList(startIndex, currentMessageCount).any { it.fromUser }
}

internal fun isListNearBottom(
    totalItemsCount: Int,
    lastVisibleIndex: Int,
    lastVisibleEndOffset: Int,
    viewportEndOffset: Int,
    canScrollForward: Boolean,
    bottomThresholdPx: Int = 0,
): Boolean {
    if (totalItemsCount <= 0 || lastVisibleIndex < 0) return true
    if (!canScrollForward) return true
    return lastVisibleIndex >= totalItemsCount - 1 &&
        (lastVisibleEndOffset - viewportEndOffset) <= bottomThresholdPx
}
