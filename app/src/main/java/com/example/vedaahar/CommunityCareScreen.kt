package com.example.vedaahar

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.vedaahar.care.*
import com.example.vedaahar.booking.*

@Composable
fun CommunityCareScreen(modifier: Modifier = Modifier, onBack: () -> Unit = {},
    doctorModel: DoctorDirectoryViewModel? = null, bookingModel: BookingViewModel? = null,
    discoveryModel: HospitalFinderViewModel? = null, onSignIn: () -> Unit = {}) {
    val context = LocalContext.current
    val factory = remember(context) { BookingFactory(context) }
    val appointments = bookingModel ?: viewModel<BookingViewModel>(factory = factory)
    val booking by appointments.state.collectAsState()
    var section by rememberSaveable { mutableStateOf("home") }
    if (booking.page != BookingPage.CLOSED) {
        AppointmentScreen(appointments,onSignIn,onBrowseDoctors = { appointments.back(); section = "doctors" })
    } else when (section) {
        "doctors" -> DoctorDirectoryScreen(onBack = { section = "home" },modifier = modifier,
            model = doctorModel ?: viewModel(),bookingModel = appointments,onSignIn = onSignIn)
        "hospitals" -> FindHospitalsScreen(discoveryModel ?: viewModel(),onBack = { section = "home" },modifier = modifier)
        else -> {
            BackHandler(onBack = onBack)
            CommunityCareLanding(modifier,onBack,onHospitals = { section = "hospitals" },
                onDoctors = { section = "doctors" },onAppointments = { appointments.openMine() })
        }
    }
}

/** These three static navigation images are decorative artwork, never place photos. */
@Composable
fun CommunityCareLanding(modifier: Modifier = Modifier,onBack: () -> Unit = {},
    onHospitals: () -> Unit,onDoctors: () -> Unit,onAppointments: () -> Unit) {
    Surface(modifier.fillMaxSize(),color = Color.White) {
        Column {
            CareHeader("Community Care",onBack)
            LazyColumn(Modifier.fillMaxSize().testTag("community-care-landing"),
                contentPadding = PaddingValues(start = 16.dp,end = 16.dp,top = 12.dp,bottom = 112.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                item { Text("Find nearby Ayurvedic hospitals, browse verified doctors and manage your appointments.",
                    color = CareBody,fontFamily = FontFamily.SansSerif,fontSize = 15.sp,lineHeight = 22.sp,
                    modifier = Modifier.padding(bottom = 6.dp)) }
                item { CareFeatureCard("Nearby Hospitals","Search and find nearby Ayurvedic hospitals in your city.",
                    "Find Hospitals",CareSymbol.HOSPITAL,R.drawable.care_hospital_illustration,true,"care-hospitals",onHospitals) }
                item { CareFeatureCard("Browse Verified Doctors","Find qualified and verified Ayurvedic doctors.",
                    "Browse Doctors",CareSymbol.DOCTOR,R.drawable.care_doctor_illustration,false,"care-doctors",onDoctors) }
                item { CareFeatureCard("Appointments","View, manage and cancel your appointments.",
                    "View Appointments",CareSymbol.CALENDAR,R.drawable.care_calendar_illustration,false,"care-appointments",onAppointments) }
            }
        }
    }
}

@Composable
private fun CareFeatureCard(title: String,description: String,button: String,symbol: CareSymbol,
    image: Int,primary: Boolean,tag: String,onClick: () -> Unit) {
    Card(onClick = onClick,modifier = Modifier.fillMaxWidth().testTag(tag),shape = RoundedCornerShape(18.dp),
        border = BorderStroke(1.dp,if (primary) Color(0xFFD4E9E1) else Color(0xFFE7EAE8)),
        colors = CardDefaults.cardColors(containerColor = if (primary) Color(0xFFEAF6F1) else Color.White),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp)) {
        BoxWithConstraints(Modifier.fillMaxWidth().padding(12.dp)) {
            val imageWidth = if (maxWidth >= 330.dp) 108.dp else if (maxWidth >= 290.dp) 92.dp else 72.dp
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp),verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f),verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp),verticalAlignment = Alignment.Top) {
                        Box(Modifier.size(42.dp).clip(RoundedCornerShape(12.dp)).background(
                            if (primary) Color.White.copy(alpha = .85f) else Color(0xFFE5F2EC)),contentAlignment = Alignment.Center) {
                            CareIcon(symbol,Modifier.size(28.dp))
                        }
                        Column(Modifier.weight(1f),verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text(title,color = CareInk,fontFamily = FontFamily.SansSerif,fontWeight = FontWeight.SemiBold,
                                fontSize = 17.sp,lineHeight = 21.sp)
                            Text(description,color = CareBody,fontFamily = FontFamily.SansSerif,fontSize = 13.sp,lineHeight = 18.sp)
                        }
                    }
                    if (primary) Button(onClick,Modifier.fillMaxWidth().heightIn(min = 44.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = CareGreen),
                        contentPadding = PaddingValues(horizontal = 12.dp,vertical = 10.dp)) {
                        Text(button,fontSize = 14.sp,fontFamily = FontFamily.SansSerif,fontWeight = FontWeight.Medium)
                        Spacer(Modifier.weight(1f));CareIcon(CareSymbol.ARROW,Modifier.size(20.dp),Color.White)
                    } else OutlinedButton(onClick,Modifier.fillMaxWidth().heightIn(min = 44.dp),
                        border = BorderStroke(1.dp,CareGreen),contentPadding = PaddingValues(horizontal = 10.dp,vertical = 10.dp)) {
                        Text(button,color = CareInk,fontSize = 14.sp,fontFamily = FontFamily.SansSerif,fontWeight = FontWeight.Medium)
                    }
                }
                Image(painterResource(image),contentDescription = null,contentScale = ContentScale.Crop,
                    modifier = Modifier.width(imageWidth).height(140.dp).clip(RoundedCornerShape(13.dp)))
            }
        }
    }
}
