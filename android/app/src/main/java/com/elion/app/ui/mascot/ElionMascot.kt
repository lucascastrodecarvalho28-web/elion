package com.elion.app.ui.mascot

import android.content.Context
import android.provider.Settings
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver

/**
 * Placeholder geométrico temporário do mascote (B.6.2).
 * A aparência definitiva depende de aprovação do Lucas na etapa B.6.3.
 *
 * Não conhece [com.elion.app.ui.chat.ChatViewModel], sessão nem rede.
 * Animação contínua ocorre somente em [MascotState.SENDING] com animações
 * habilitadas pelo sistema e enquanto o ciclo de vida estiver em RESUMED.
 */
@Composable
fun ElionMascot(
    state: MascotState,
    modifier: Modifier = Modifier,
    size: Dp = 40.dp,
    contentDescription: String? = null,
    animationsEnabled: Boolean = rememberSystemAnimationsEnabled(),
    isResumed: Boolean = rememberIsLifecycleResumed(),
) {
    val colorScheme = MaterialTheme.colorScheme
    val effectiveAnimationsEnabled = animationsEnabled && isResumed

    val targetAccent: Color = when (state) {
        MascotState.IDLE -> colorScheme.primary
        MascotState.SENDING -> colorScheme.primary
        MascotState.REPLIED -> colorScheme.tertiary
        MascotState.ERROR -> colorScheme.error
    }
    val accentColor by animateColorAsState(
        targetValue = targetAccent,
        animationSpec = if (effectiveAnimationsEnabled) {
            tween(durationMillis = TRANSITION_DURATION_MS)
        } else {
            snap()
        },
        label = "mascotAccent",
    )

    val containerColor = colorScheme.surfaceVariant
    val animateContinuously = shouldAnimateContinuously(state, effectiveAnimationsEnabled)

    val pulseScale = if (animateContinuously) {
        val transition = rememberInfiniteTransition(label = "mascotSendingPulse")
        val value by transition.animateFloat(
            initialValue = 0.94f,
            targetValue = 1.04f,
            animationSpec = infiniteRepeatable(
                animation = tween(durationMillis = PULSE_DURATION_MS),
                repeatMode = RepeatMode.Reverse,
            ),
            label = "mascotPulseScale",
        )
        value
    } else {
        1f
    }

    val pulseAlpha = if (animateContinuously) {
        0.78f + ((pulseScale - 0.94f) / 0.10f) * 0.22f
    } else {
        1f
    }

    val semanticsModifier = if (contentDescription != null) {
        modifier.semantics { this.contentDescription = contentDescription }
    } else {
        modifier
    }

    Canvas(modifier = semanticsModifier.size(size)) {
        val baseRadius = (this.size.minDimension / 2f) * 0.88f
        val strokeWidth = (this.size.minDimension * 0.09f).coerceAtLeast(2f)

        drawCircle(
            color = containerColor,
            radius = baseRadius,
        )

        drawCircle(
            color = accentColor.copy(alpha = if (state == MascotState.IDLE) 0.7f else pulseAlpha),
            radius = (baseRadius - strokeWidth / 2f) * pulseScale,
            style = Stroke(width = strokeWidth, cap = StrokeCap.Round),
        )

        when (state) {
            MascotState.IDLE -> {
                drawCircle(
                    color = accentColor.copy(alpha = 0.55f),
                    radius = baseRadius * 0.24f,
                )
            }
            MascotState.SENDING -> {
                drawArc(
                    color = accentColor,
                    startAngle = -90f,
                    sweepAngle = 120f,
                    useCenter = false,
                    style = Stroke(width = strokeWidth * 1.15f, cap = StrokeCap.Round),
                )
            }
            MascotState.REPLIED -> {
                drawCircle(
                    color = accentColor,
                    radius = baseRadius * 0.34f,
                )
            }
            MascotState.ERROR -> {
                drawCircle(
                    color = accentColor,
                    radius = baseRadius * 0.28f,
                )
            }
        }
    }
}

/**
 * Lê `ANIMATOR_DURATION_SCALE` somente na entrada em composição e ao retomar
 * o ciclo de vida (`ON_RESUME`), evitando leituras repetidas em recomposições.
 * Em caso de erro ou valor inválido, adota fallback conservador (`false`).
 */
@Composable
fun rememberSystemAnimationsEnabled(): Boolean {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var enabled by remember(context) { mutableStateOf(readSystemAnimationsEnabled(context)) }

    DisposableEffect(lifecycleOwner, context) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                enabled = readSystemAnimationsEnabled(context)
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    return enabled
}

/**
 * Informa se o ciclo de vida atual está em estado `RESUMED`, permitindo
 * interromper animações contínuas quando o app vai para segundo plano.
 */
@Composable
fun rememberIsLifecycleResumed(): Boolean {
    val lifecycleOwner = LocalLifecycleOwner.current
    var resumed by remember(lifecycleOwner) {
        mutableStateOf(lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> resumed = true
                Lifecycle.Event.ON_PAUSE,
                Lifecycle.Event.ON_STOP,
                Lifecycle.Event.ON_DESTROY,
                -> resumed = false
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    return resumed
}

internal fun readSystemAnimationsEnabled(context: Context): Boolean = try {
    val scale = Settings.Global.getFloat(
        context.contentResolver,
        Settings.Global.ANIMATOR_DURATION_SCALE,
        0f,
    )
    scale.isFinite() && scale > 0f
} catch (_: Exception) {
    false
}

private const val TRANSITION_DURATION_MS = 220
private const val PULSE_DURATION_MS = 900
