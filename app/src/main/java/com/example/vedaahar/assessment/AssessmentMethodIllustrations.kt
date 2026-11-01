package com.example.vedaahar.assessment

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale

internal enum class DoshaEmblem { Wind, Fire, Leaf }

/** Decorative, resolution-independent symbols; names and meanings are separate accessible text. */
@Composable
internal fun DoshaEmblemIllustration(emblem: DoshaEmblem, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val palette = when (emblem) {
            DoshaEmblem.Wind -> listOf(Color(0xFFB9EAFE), Color(0xFF69CAF2))
            DoshaEmblem.Fire -> listOf(Color(0xFFFFCD78), Color(0xFFFFA438))
            DoshaEmblem.Leaf -> listOf(Color(0xFFAAD15F), Color(0xFF65A73B))
        }
        drawCircle(Brush.radialGradient(palette, center = Offset(size.width * .3f, size.height * .2f), radius = size.width))
        scale(size.width / 100f, size.height / 100f, pivot = Offset.Zero) {
            when (emblem) {
                DoshaEmblem.Wind -> {
                    val wind = Path().apply {
                        moveTo(21f, 47f); cubicTo(40f, 61f, 80f, 48f, 74f, 30f)
                        cubicTo(69f, 13f, 43f, 19f, 47f, 34f); cubicTo(50f, 44f, 64f, 39f, 61f, 31f)
                        moveTo(25f, 59f); cubicTo(5f, 73f, 33f, 90f, 39f, 73f)
                        cubicTo(44f, 60f, 26f, 60f, 27f, 70f)
                        moveTo(51f, 62f); cubicTo(86f, 45f, 91f, 83f, 70f, 83f)
                        cubicTo(56f, 83f, 59f, 65f, 72f, 68f)
                    }
                    drawPath(wind, Color(0xFF149DDD), style = Stroke(5f, cap = StrokeCap.Round, join = StrokeJoin.Round))
                }
                DoshaEmblem.Fire -> {
                    drawPath(Path().apply {
                        moveTo(50f, 14f); cubicTo(60f, 31f, 75f, 37f, 76f, 58f)
                        cubicTo(80f, 91f, 23f, 97f, 23f, 61f)
                        cubicTo(22f, 48f, 29f, 39f, 33f, 33f)
                        cubicTo(32f, 48f, 43f, 48f, 41f, 36f)
                        cubicTo(40f, 28f, 50f, 21f, 50f, 14f); close()
                    }, Color(0xFFFF7A0C))
                    drawPath(Path().apply {
                        moveTo(50f, 49f); cubicTo(52f, 62f, 64f, 65f, 62f, 77f)
                        cubicTo(60f, 92f, 35f, 87f, 38f, 74f)
                        cubicTo(40f, 66f, 47f, 60f, 50f, 49f); close()
                    }, Color(0xFFFFF0B2))
                }
                DoshaEmblem.Leaf -> {
                    val leaf = Color(0xFFE1F2B3)
                    drawPath(Path().apply {
                        moveTo(50f, 83f); cubicTo(21f, 79f, 20f, 56f, 20f, 39f)
                        cubicTo(47f, 42f, 56f, 57f, 50f, 83f); close()
                        moveTo(50f, 83f); cubicTo(48f, 52f, 65f, 43f, 80f, 40f)
                        cubicTo(83f, 66f, 74f, 80f, 50f, 83f); close()
                        moveTo(50f, 57f); cubicTo(32f, 42f, 41f, 30f, 50f, 17f)
                        cubicTo(62f, 34f, 67f, 43f, 50f, 57f); close()
                    }, leaf)
                    drawPath(Path().apply {
                        moveTo(50f, 88f); cubicTo(50f, 69f, 59f, 56f, 69f, 51f)
                        moveTo(50f, 78f); lineTo(32f, 53f)
                    }, Color(0xFF6DA83C), style = Stroke(3f, cap = StrokeCap.Round))
                }
            }
        }
    }
}

@Composable
internal fun AssessmentMethodGlyph(voice: Boolean, color: Color, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val w = size.width
        val h = size.height
        val stroke = Stroke(w * .08f, cap = StrokeCap.Round, join = StrokeJoin.Round)
        if (voice) {
            drawRoundRect(color, Offset(w * .36f, h * .04f), Size(w * .28f, h * .55f), CornerRadius(w * .14f))
            drawPath(Path().apply {
                moveTo(w * .19f, h * .4f)
                cubicTo(w * .19f, h * .89f, w * .81f, h * .89f, w * .81f, h * .4f)
                moveTo(w * .5f, h * .77f); lineTo(w * .5f, h * .96f)
                moveTo(w * .35f, h * .96f); lineTo(w * .65f, h * .96f)
            }, color, style = stroke)
        } else {
            drawRoundRect(color, Offset(w * .15f, h * .06f), Size(w * .7f, h * .88f), CornerRadius(w * .04f), style = stroke)
            for (y in listOf(.31f, .5f, .69f)) {
                drawLine(color, Offset(w * .33f, h * y), Offset(w * .67f, h * y), w * .065f, StrokeCap.Round)
            }
        }
    }
}

@Composable
internal fun AssessmentChevron(modifier: Modifier, color: Color) {
    Canvas(modifier) {
        drawPath(Path().apply {
            moveTo(size.width * .3f, size.height * .1f)
            lineTo(size.width * .7f, size.height * .5f)
            lineTo(size.width * .3f, size.height * .9f)
        }, color, style = Stroke(size.width * .15f, cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}
