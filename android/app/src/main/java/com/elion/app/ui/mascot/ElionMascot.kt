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
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import kotlin.math.PI
import kotlin.math.sin

/**
 * Identidade visual do mascote do Elion — "Cápsula Viva" (B.6.3).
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

    val bodyColor = if (colorScheme.primaryContainer.luminance() > colorScheme.primary.luminance()) {
        colorScheme.primaryContainer
    } else {
        colorScheme.primary
    }
    val visorColor = if (colorScheme.onPrimaryContainer.luminance() < colorScheme.onPrimary.luminance()) {
        colorScheme.onPrimaryContainer
    } else {
        colorScheme.onPrimary
    }
    val visorIdleGlyphColor = if (visorColor == colorScheme.onPrimaryContainer) {
        colorScheme.primaryContainer
    } else {
        colorScheme.onPrimaryContainer
    }
    val glyphColor = when (state) {
        MascotState.IDLE, MascotState.SENDING -> visorIdleGlyphColor
        MascotState.REPLIED, MascotState.ERROR -> {
            if (accentColor.luminance() < 0.35f) {
                lerp(accentColor, Color.White, 0.55f)
            } else {
                accentColor
            }
        }
    }

    val animateContinuously = shouldAnimateContinuously(state, effectiveAnimationsEnabled)
    val pulsePhase = if (animateContinuously) {
        val transition = rememberInfiniteTransition(label = "mascotSendingPulse")
        val value by transition.animateFloat(
            initialValue = 0f,
            targetValue = 1f,
            animationSpec = infiniteRepeatable(
                animation = tween(durationMillis = PULSE_DURATION_MS),
                repeatMode = RepeatMode.Restart,
            ),
            label = "mascotPulsePhase",
        )
        value
    } else {
        0f
    }

    val glyphKind = mascotGlyphKind(state)
    val semanticsModifier = if (contentDescription != null) {
        modifier.semantics { this.contentDescription = contentDescription }
    } else {
        modifier
    }

    Canvas(modifier = semanticsModifier.size(size)) {
        val unit = this.size.minDimension
        val canvasWidth = this.size.width

        // Detalhe superior discreto.
        val capWidth = unit * 0.26f
        val capHeight = (unit * 0.085f).coerceAtLeast(2f)
        val capLeft = (canvasWidth - capWidth) / 2f
        val capTop = unit * 0.08f
        drawRoundRect(
            color = accentColor,
            topLeft = Offset(capLeft, capTop),
            size = Size(capWidth, capHeight),
            cornerRadius = CornerRadius(capHeight / 2f, capHeight / 2f),
        )

        // Silhueta compacta de cápsula arredondada.
        val bodyWidth = unit * 0.84f
        val bodyHeight = unit * 0.68f
        val bodyLeft = (canvasWidth - bodyWidth) / 2f
        val bodyTop = unit * 0.21f
        val bodyCorner = bodyHeight * 0.42f
        drawRoundRect(
            color = bodyColor,
            topLeft = Offset(bodyLeft, bodyTop),
            size = Size(bodyWidth, bodyHeight),
            cornerRadius = CornerRadius(bodyCorner, bodyCorner),
        )

        // Borda de acento para reforçar a diferenciação por estado.
        val rimStrokeWidth = (unit * 0.055f).coerceAtLeast(1.5f)
        drawRoundRect(
            color = accentColor,
            topLeft = Offset(bodyLeft, bodyTop),
            size = Size(bodyWidth, bodyHeight),
            cornerRadius = CornerRadius(bodyCorner, bodyCorner),
            style = Stroke(width = rimStrokeWidth),
        )

        // Visor frontal escuro.
        val visorWidth = bodyWidth * 0.74f
        val visorHeight = bodyHeight * 0.56f
        val visorLeft = (canvasWidth - visorWidth) / 2f
        val visorTop = bodyTop + (bodyHeight - visorHeight) / 2f
        val visorCorner = visorHeight * 0.42f
        drawRoundRect(
            color = visorColor,
            topLeft = Offset(visorLeft, visorTop),
            size = Size(visorWidth, visorHeight),
            cornerRadius = CornerRadius(visorCorner, visorCorner),
        )

        val visorCenterX = visorLeft + visorWidth / 2f
        val visorCenterY = visorTop + visorHeight / 2f

        when (glyphKind) {
            MascotGlyphKind.CIRCULAR_EYES -> {
                val eyeRadius = (visorHeight * 0.16f).coerceAtLeast(2f)
                val eyeOffsetX = visorWidth * 0.21f
                drawCircle(
                    color = glyphColor,
                    radius = eyeRadius,
                    center = Offset(visorCenterX - eyeOffsetX, visorCenterY),
                )
                drawCircle(
                    color = glyphColor,
                    radius = eyeRadius,
                    center = Offset(visorCenterX + eyeOffsetX, visorCenterY),
                )
            }
            MascotGlyphKind.HORIZONTAL_BARS -> {
                val maxBarWidth = visorWidth * 0.58f
                val barHeight = (visorHeight * 0.115f).coerceAtLeast(1.8f)
                val barGap = visorHeight * 0.23f
                val barCorner = barHeight / 2f
                for (index in 0..2) {
                    val fraction = mascotBarWidthFraction(
                        barIndex = index,
                        phase = pulsePhase,
                        animateContinuously = animateContinuously,
                    )
                    val barWidth = maxBarWidth * fraction
                    val barCenterY = visorCenterY + (index - 1) * barGap
                    val alpha = if (animateContinuously) 0.72f + (fraction - 0.45f) * 0.5f else 1f
                    drawRoundRect(
                        color = glyphColor.copy(alpha = alpha.coerceIn(0.65f, 1f)),
                        topLeft = Offset(visorCenterX - barWidth / 2f, barCenterY - barHeight / 2f),
                        size = Size(barWidth, barHeight),
                        cornerRadius = CornerRadius(barCorner, barCorner),
                    )
                }
            }
            MascotGlyphKind.ARCHED_EYES -> {
                val archWidth = visorWidth * 0.24f
                val archHeight = visorHeight * 0.28f
                val archOffsetX = visorWidth * 0.21f
                val archStroke = (visorHeight * 0.11f).coerceAtLeast(1.8f)
                val archTop = visorCenterY - archHeight * 0.28f
                drawArc(
                    color = glyphColor,
                    startAngle = 200f,
                    sweepAngle = 140f,
                    useCenter = false,
                    topLeft = Offset(visorCenterX - archOffsetX - archWidth / 2f, archTop),
                    size = Size(archWidth, archHeight),
                    style = Stroke(width = archStroke, cap = StrokeCap.Round),
                )
                drawArc(
                    color = glyphColor,
                    startAngle = 200f,
                    sweepAngle = 140f,
                    useCenter = false,
                    topLeft = Offset(visorCenterX + archOffsetX - archWidth / 2f, archTop),
                    size = Size(archWidth, archHeight),
                    style = Stroke(width = archStroke, cap = StrokeCap.Round),
                )
            }
            MascotGlyphKind.EXCLAMATION -> {
                val strokeWidth = (visorHeight * 0.14f).coerceAtLeast(2f)
                val lineTop = visorTop + visorHeight * 0.21f
                val lineBottom = visorTop + visorHeight * 0.55f
                drawLine(
                    color = glyphColor,
                    start = Offset(visorCenterX, lineTop),
                    end = Offset(visorCenterX, lineBottom),
                    strokeWidth = strokeWidth,
                    cap = StrokeCap.Round,
                )
                drawCircle(
                    color = glyphColor,
                    radius = strokeWidth * 0.52f,
                    center = Offset(visorCenterX, visorTop + visorHeight * 0.77f),
                )
            }
        }
    }
}

internal enum class MascotGlyphKind {
    CIRCULAR_EYES,
    HORIZONTAL_BARS,
    ARCHED_EYES,
    EXCLAMATION,
}

internal fun mascotGlyphKind(state: MascotState): MascotGlyphKind = when (state) {
    MascotState.IDLE -> MascotGlyphKind.CIRCULAR_EYES
    MascotState.SENDING -> MascotGlyphKind.HORIZONTAL_BARS
    MascotState.REPLIED -> MascotGlyphKind.ARCHED_EYES
    MascotState.ERROR -> MascotGlyphKind.EXCLAMATION
}

internal fun mascotBarWidthFraction(
    barIndex: Int,
    phase: Float,
    animateContinuously: Boolean,
): Float {
    if (!animateContinuously) {
        return when (barIndex) {
            0 -> 0.92f
            1 -> 0.72f
            else -> 0.52f
        }
    }
    val offset = (barIndex % 3) * (2.0 * PI / 3.0)
    val wave = (sin(phase * 2.0 * PI - offset) + 1.0) / 2.0
    return (0.45f + wave.toFloat() * 0.55f).coerceIn(0.45f, 1f)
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
