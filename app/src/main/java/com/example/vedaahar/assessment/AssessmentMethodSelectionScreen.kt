package com.example.vedaahar.assessment

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.vedaahar.R
import com.example.vedaahar.ui.theme.DarkForestGreen
import com.example.vedaahar.ui.theme.ForestGreen
import com.example.vedaahar.ui.theme.VedAaharTheme

/** Method selection only: opening this screen never resets or saves an assessment. */
@Composable
fun AssessmentMethodSelectionScreen(
    onBack: () -> Unit,
    onTextAssessment: () -> Unit,
    onVoiceAssessment: () -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier.fillMaxSize().background(
            Brush.verticalGradient(listOf(Color(0xFFFFFEF9), Color(0xFFF4FAF3), Color.White))
        ),
        contentAlignment = Alignment.TopCenter
    ) {
        Column(
            modifier = Modifier
                .widthIn(max = 600.dp)
                .fillMaxWidth()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp)
                .padding(bottom = 24.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Row(Modifier.fillMaxWidth()) {
                IconButton(onClick = onBack, modifier = Modifier.size(48.dp)) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back to home", tint = DarkForestGreen)
                }
            }
            Text(
                "Dosha Test",
                modifier = Modifier.semantics { heading() },
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
                color = DarkForestGreen,
                fontSize = 32.sp,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(12.dp))
            Text(
                "Discover your unique mind-body type based on Ayurvedic principles.",
                style = MaterialTheme.typography.bodyLarge,
                color = Color(0xFF42535A),
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(12.dp))
            Image(
                painter = painterResource(R.drawable.dosha_selection_meditation),
                contentDescription = null,
                modifier = Modifier.fillMaxWidth().aspectRatio(2f),
                contentScale = ContentScale.Fit
            )
            Row(
                Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 20.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                DoshaIndicator("Vata", "Movement\n& Creativity", DoshaEmblem.Wind, Modifier.weight(1f))
                DoshaIndicator("Pitta", "Transformation\n& Focus", DoshaEmblem.Fire, Modifier.weight(1f))
                DoshaIndicator("Kapha", "Stability\n& Nourishment", DoshaEmblem.Leaf, Modifier.weight(1f))
            }
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(24.dp),
                color = Color.White,
                shadowElevation = 5.dp
            ) {
                Column(
                    Modifier.padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Text(
                        "Choose your assessment method",
                        modifier = Modifier.semantics { heading() },
                        style = MaterialTheme.typography.headlineSmall,
                        fontSize = 18.sp,
                        lineHeight = 24.sp,
                        fontWeight = FontWeight.Bold,
                        color = Color(0xFF10252C)
                    )
                    AssessmentMethodCard(
                        title = "Text Based Assessment",
                        subtitle = "Answer questions by tapping",
                        voice = false,
                        onClick = onTextAssessment
                    )
                    AssessmentMethodCard(
                        title = "Voice Based Assessment",
                        subtitle = "Answer questions by speaking",
                        voice = true,
                        onClick = onVoiceAssessment
                    )
                }
            }
        }
    }
}

@Composable
private fun DoshaIndicator(name: String, description: String, emblem: DoshaEmblem, modifier: Modifier) {
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        DoshaEmblemIllustration(emblem, Modifier.size(66.dp))
        Spacer(Modifier.height(6.dp))
        Text(
            name,
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.Bold,
            color = when (emblem) {
                DoshaEmblem.Wind -> Color(0xFF123C58)
                DoshaEmblem.Fire -> Color(0xFF9B361D)
                DoshaEmblem.Leaf -> DarkForestGreen
            }
        )
        Text(
            description,
            style = MaterialTheme.typography.bodyMedium,
            fontSize = 13.sp,
            lineHeight = 19.sp,
            textAlign = TextAlign.Center,
            color = Color(0xFF526269)
        )
    }
}

@Composable
private fun AssessmentMethodCard(title: String, subtitle: String, voice: Boolean, onClick: () -> Unit) {
    val accent = if (voice) ForestGreen else Color(0xFF118BC9)
    Surface(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = if (voice) Color(0xFFF2FBF6) else Color(0xFFF0F9FF),
        border = BorderStroke(1.dp, if (voice) Color(0xFFCBE8D8) else Color(0xFFBDE2F8))
    ) {
        Row(
            Modifier.heightIn(min = 76.dp).padding(horizontal = 10.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Surface(shape = CircleShape, color = if (voice) Color(0xFFD8F2E4) else Color(0xFFCAEAFB)) {
                AssessmentMethodGlyph(voice, accent, Modifier.padding(10.dp).size(24.dp))
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(
                    title,
                    style = MaterialTheme.typography.bodyLarge,
                    fontWeight = FontWeight.Bold,
                    color = Color(0xFF10252C),
                    fontSize = 16.sp,
                    lineHeight = 22.sp
                )
                Text(subtitle, style = MaterialTheme.typography.bodyMedium, color = Color(0xFF526970), fontSize = 13.sp, lineHeight = 19.sp)
            }
            AssessmentChevron(Modifier.size(14.dp), DarkForestGreen)
        }
    }
}

@Preview(showBackground = true, widthDp = 390, heightDp = 844)
@Composable
private fun AssessmentMethodSelectionPreview() {
    VedAaharTheme { AssessmentMethodSelectionScreen({}, {}, {}) }
}
