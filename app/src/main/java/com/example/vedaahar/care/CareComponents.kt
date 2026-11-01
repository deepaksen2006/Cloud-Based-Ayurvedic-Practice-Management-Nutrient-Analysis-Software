package com.example.vedaahar.care

import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowInsetsControllerCompat

val CareGreen = Color(0xFF12614B)
val CareInk = Color(0xFF074C36)
val CareBody = Color(0xFF565E66)
enum class CareSymbol { HOSPITAL,DOCTOR,CALENDAR,LOCATION,ARROW,BACK,CLOSE,DIRECTIONS }

@Composable
fun CareHeader(title: String,onBack: () -> Unit) {
    val window = LocalActivity.current?.window
    DisposableEffect(window) {
        val controller = window?.let { WindowInsetsControllerCompat(it,it.decorView) }
        val previous = controller?.isAppearanceLightStatusBars
        controller?.isAppearanceLightStatusBars = false
        onDispose { if (previous != null) controller.isAppearanceLightStatusBars = previous }
    }
    Row(Modifier.fillMaxWidth().background(CareGreen).statusBarsPadding().heightIn(min = 62.dp).padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = onBack,modifier = Modifier.semantics { contentDescription = "Back" }) {
            CareIcon(CareSymbol.BACK,Modifier.size(26.dp),Color.White)
        }
        Text(title,Modifier.padding(start = 8.dp),color = Color.White,fontFamily = FontFamily.SansSerif,
            fontWeight = FontWeight.SemiBold,fontSize = 22.sp)
    }
}

@Composable
fun CareIcon(symbol: CareSymbol,modifier: Modifier = Modifier,color: Color = CareGreen) {
    Canvas(modifier) {
        fun p(x: Float,y: Float) = Offset(size.width*x/24,size.height*y/24)
        fun line(x: Float,y: Float,x2: Float,y2: Float) = drawLine(color,p(x,y),p(x2,y2),size.width*.075f,StrokeCap.Round)
        fun box(x: Float,y: Float,w: Float,h: Float,c: Color = color) = drawRoundRect(c,p(x,y),Size(size.width*w/24,size.height*h/24),CornerRadius(size.width*.04f))
        when(symbol) {
            CareSymbol.HOSPITAL -> {
                box(3f,8f,18f,14f);box(8f,2f,8f,12f);box(10.8f,4f,2.4f,6f,Color.White);box(9f,5.8f,6f,2.4f,Color.White)
                for (x in listOf(5f,16f)) for (y in listOf(11f,16f)) box(x,y,3f,2f,Color.White)
                box(10f,16f,4f,6f,Color.White)
            }
            CareSymbol.CALENDAR -> {
                box(3f,5f,18f,17f);box(6f,10f,12f,9f,Color.White);line(7f,3f,7f,7f);line(17f,3f,17f,7f)
                for (x in listOf(8f,13f)) for (y in listOf(12f,16f)) box(x,y,3f,2f)
            }
            CareSymbol.DOCTOR -> {
                drawCircle(color,size.width*.18f,p(12f,6f))
                val path = Path().apply { moveTo(p(3f,22f).x,p(3f,22f).y);cubicTo(p(3f,10f).x,p(3f,10f).y,p(21f,10f).x,p(21f,10f).y,p(21f,22f).x,p(21f,22f).y) }
                drawPath(path,color,style = Stroke(size.width*.065f));line(8f,13f,8f,19f);line(16f,13f,16f,18f)
                drawCircle(color,size.width*.085f,p(16f,19f),style = Stroke(size.width*.05f));line(7f,19f,10f,19f)
            }
            CareSymbol.LOCATION -> {
                drawCircle(color,size.width*.28f,p(12f,8f),style = Stroke(size.width*.07f))
                drawCircle(color,size.width*.075f,p(12f,8f));line(6f,12f,12f,22f);line(18f,12f,12f,22f)
            }
            CareSymbol.BACK -> { line(19f,12f,5f,12f);line(5f,12f,11f,6f);line(5f,12f,11f,18f) }
            CareSymbol.ARROW -> { line(5f,12f,19f,12f);line(19f,12f,13f,6f);line(19f,12f,13f,18f) }
            CareSymbol.CLOSE -> { line(6f,6f,18f,18f);line(18f,6f,6f,18f) }
            CareSymbol.DIRECTIONS -> {
                val path = Path().apply { moveTo(p(3f,10f).x,p(3f,10f).y);lineTo(p(21f,3f).x,p(21f,3f).y);lineTo(p(14f,21f).x,p(14f,21f).y);lineTo(p(11f,13f).x,p(11f,13f).y);close() }
                drawPath(path,color,style = Stroke(size.width*.065f))
            }
        }
    }
}
