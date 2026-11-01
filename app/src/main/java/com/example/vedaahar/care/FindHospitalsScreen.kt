package com.example.vedaahar.care

import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.core.net.toUri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.*
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.SubcomposeAsyncImage
import coil.compose.AsyncImagePainter
import coil.compose.SubcomposeAsyncImageContent
import coil.size.Size
import coil.request.ImageRequest
import coil.ImageLoader
import coil.imageLoader
import coil.request.CachePolicy
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import java.net.URI
import java.util.Locale

@Composable
fun FindHospitalsScreen(model: HospitalFinderViewModel,onBack: () -> Unit,modifier: Modifier = Modifier,
    onDirections: ((ExternalHospital) -> Boolean)? = null,imageLoader: ImageLoader? = null,
    imageBaseUrl: String = BuildConfig.HOSPITAL_DISCOVERY_API_BASE_URL) {
    val state by model.state.collectAsState()
    var query by rememberSaveable { mutableStateOf(state.query) }
    var directionError by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    fun search() { focus.clearFocus();keyboard?.hide();directionError = false;model.search(query) }
    BackHandler(onBack = onBack)
    Surface(modifier.fillMaxSize(),color = Color.White) {
        Column {
            CareHeader("Find Hospitals",onBack)
            LazyColumn(Modifier.fillMaxSize().imePadding().testTag("hospital-finder"),
                contentPadding = PaddingValues(start = 16.dp,end = 16.dp,top = 16.dp,bottom = 144.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                item { OutlinedTextField(query,{ query = it.take(120) },Modifier.fillMaxWidth().testTag("hospital-location"),
                    placeholder = { Text("Enter city or location",fontFamily = FontFamily.SansSerif,fontSize = 15.sp) },
                    singleLine = true,shape = RoundedCornerShape(28.dp),
                    leadingIcon = { CareIcon(CareSymbol.LOCATION,Modifier.size(22.dp)) },
                    trailingIcon = { if (query.isNotEmpty()) IconButton(onClick = { query = "";model.clear() },
                        modifier = Modifier.semantics { contentDescription = "Clear location" }) { CareIcon(CareSymbol.CLOSE,Modifier.size(20.dp)) } },
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),keyboardActions = KeyboardActions(onSearch = { search() })) }
                item { Button(onClick = { search() },Modifier.fillMaxWidth().heightIn(min = 50.dp),enabled = !state.loading,
                    colors = ButtonDefaults.buttonColors(containerColor = CareGreen)) {
                    Text("Search Hospitals",fontFamily = FontFamily.SansSerif,fontSize = 16.sp,fontWeight = FontWeight.SemiBold)
                } }
                if (state.loading) item {
                    LinearProgressIndicator(Modifier.fillMaxWidth());Text("Finding healthcare facilities…",
                        Modifier.semantics { liveRegion = LiveRegionMode.Polite },color = CareBody)
                }
                state.error?.let { error -> item {
                    Text(when(error) {
                        FinderError.INPUT -> "Enter a city or location with at least two letters."
                        FinderError.LOCATION -> "Location not found. Check the spelling or add the state."
                        FinderError.AMBIGUOUS -> "Several locations match. Add the district or state."
                        FinderError.OFFLINE -> "You appear to be offline. Check your connection and retry."
                        FinderError.CONFIGURATION -> "Hospital search is not configured yet. Please try again later."
                        FinderError.RATE -> "Hospital search is busy or its free daily limit has been reached. Please try later."
                        FinderError.SERVER -> "Hospital search is temporarily unavailable. Please retry."
                    },color = MaterialTheme.colorScheme.error,modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                    if (error !in setOf(FinderError.INPUT,FinderError.LOCATION,FinderError.AMBIGUOUS))
                        OutlinedButton(onClick = model::retry) { Text("Retry") }
                } }
                if (!state.searched && state.error == null) item {
                    Text("Search a city or neighbourhood to find Ayurvedic hospitals and clinics.",color = CareBody,fontSize = 15.sp,lineHeight = 22.sp)
                }
                if (state.searched && !state.loading && state.error == null) {
                    item {
                        Text(state.location,fontWeight = FontWeight.SemiBold,color = CareInk,fontFamily = FontFamily.SansSerif)
                        Text(if (state.results.isEmpty()) "No Ayurvedic facilities are listed here. Try another location. OpenStreetMap coverage may be incomplete."
                            else "${state.results.size} public ${if (state.results.size == 1) "listing" else "listings"}",color = CareBody,fontSize = 14.sp)
                        if (state.cached) Text("Recently saved public results",fontSize = 12.sp,color = CareBody)
                    }
                    item { Text("Public place listings · Not verified by VedAmrit. No appointment booking.",color = CareBody,fontSize = 12.sp,lineHeight = 17.sp) }
                }
                if (directionError) item { Text("No maps or browser app could open directions.",color = MaterialTheme.colorScheme.error) }
                items(state.results,key = { it.placeId }) { hospital ->
                    ExternalHospitalCard(hospital,onDirections = { directionError = !(onDirections?.invoke(hospital)
                        ?: openHospitalDirections(context,hospital)) },imageLoader = imageLoader,imageBaseUrl = imageBaseUrl)
                }
                if (state.truncated) item { Text("More facilities may exist. Results are limited by public data coverage.",color = CareBody,fontSize = 12.sp) }
                if (state.searched && state.error == null && !state.loading) item {
                    ExternalLink("© OpenStreetMap contributors · ODbL","https://www.openstreetmap.org/copyright")
                    ExternalLink("Location search: © MapTiler","https://www.maptiler.com/copyright/")
                }
            }
        }
    }
}

@Composable
private fun ExternalHospitalCard(hospital: ExternalHospital,onDirections: () -> Unit,imageLoader: ImageLoader?,imageBaseUrl: String) {
    Card(Modifier.fillMaxWidth().testTag("external-hospital-${hospital.placeId}"),shape = RoundedCornerShape(18.dp),
        border = BorderStroke(1.dp,Color(0xFFE4EBE7)),colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Column(Modifier.padding(12.dp),verticalArrangement = Arrangement.spacedBy(6.dp)) {
            val photoUrl = localHospitalPhotoUrl(hospital,imageBaseUrl)
            val candidate = if (photoUrl == null) candidateHospitalPhoto(hospital) else null
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val photoWidth=if(maxWidth>=330.dp)104.dp else 80.dp
                Row(horizontalArrangement=Arrangement.spacedBy(10.dp),verticalAlignment=Alignment.Top) {
                    Box(Modifier.width(photoWidth).height(photoWidth*.75f).clip(RoundedCornerShape(10.dp))) {
                        if(photoUrl!=null) {
                            SubcomposeAsyncImage(model=ImageRequest.Builder(LocalContext.current).data(photoUrl)
                                .memoryCachePolicy(CachePolicy.DISABLED).crossfade(true).build(),
                                imageLoader=imageLoader ?: LocalContext.current.imageLoader,
                                contentDescription="Photograph of ${hospital.name}",contentScale=ContentScale.Fit,
                                modifier=Modifier.fillMaxSize().testTag("hospital-approved-photo"),
                                loading={HospitalPhotoPlaceholder()},error={HospitalPhotoPlaceholder()})
                        } else if (candidate != null) {
                            SubcomposeAsyncImage(model=ImageRequest.Builder(LocalContext.current).data(candidate.assetUrl)
                                .size(Size.ORIGINAL).crossfade(false).build(),
                                imageLoader=imageLoader ?: LocalContext.current.imageLoader,
                                contentDescription=if(candidate.identityUnverified) "Unverified candidate photo; facility identity unconfirmed"
                                    else "Unapproved local debug photo for ${hospital.name}",
                                contentScale=ContentScale.Inside,
                                modifier=Modifier.fillMaxSize().testTag("hospital-candidate-photo")) {
                                if(painter.state is AsyncImagePainter.State.Success)
                                    SubcomposeAsyncImageContent(Modifier.fillMaxSize().testTag("hospital-candidate-photo-loaded"))
                                else HospitalPhotoPlaceholder()
                            }
                        } else HospitalPhotoPlaceholder()
                    }
                    Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(4.dp)) {
                        Text(hospital.name,color=CareInk,fontFamily=FontFamily.SansSerif,fontWeight=FontWeight.SemiBold,
                            fontSize=17.sp,lineHeight=21.sp)
                        listOf(hospital.city,hospital.state).filter{it.isNotBlank()}.joinToString(", ").takeIf{it.isNotBlank()}?.let {
                            Text(it,color=CareGreen,fontSize=12.sp,lineHeight=16.sp)
                        }
                    }
                }
            }
            if(candidate!=null) Text(if(candidate.identityUnverified) "Unverified photo" else "Debug photo preview",
                modifier=Modifier.testTag("hospital-candidate-label"),fontSize=11.sp,lineHeight=15.sp,color=CareBody)
            Text(hospital.address.ifBlank { "Address not provided in OpenStreetMap." },color=CareBody,fontSize=13.sp,lineHeight=18.sp)
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                Column(Modifier.weight(1f)) {
                    hospital.distanceKm?.takeIf { it.isFinite() && it>=0 }?.let {
                        Text(String.format(Locale.US,"%.1f km away",it),color=CareBody,fontSize=12.sp)
                    }
                    hospital.sourceUrl?.takeIf{it.startsWith("https://www.openstreetmap.org/")}?.let{ExternalLink("OpenStreetMap",it)}
                }
                Button(onClick=onDirections,enabled=hospital.trustedPoint(),modifier=Modifier.heightIn(min=48.dp),
                    contentPadding=PaddingValues(horizontal=12.dp),colors=ButtonDefaults.buttonColors(containerColor=CareGreen)) {
                    CareIcon(CareSymbol.DIRECTIONS,Modifier.size(18.dp),Color.White);Spacer(Modifier.width(7.dp));Text("Directions")
                }
            }
            if(photoUrl!=null) hospital.localPhoto?.let { photo->
                Text("Photo: ${photo.attribution}",fontSize=12.sp,lineHeight=16.sp,color=CareBody)
                photo.licenseUrl?.takeIf(::safePhotoLicenseUrl)?.let{ExternalLink(photo.license,it)}
                    ?: Text(photo.license,fontSize=12.sp,color=CareBody)
            }
        }
    }
}

@Composable
private fun HospitalPhotoPlaceholder() {
    Box(Modifier.fillMaxSize().background(Color(0xFFEDF5F1))
        .testTag("hospital-photo-placeholder").semantics { contentDescription = "Hospital photo unavailable" },contentAlignment = Alignment.Center) {
        CareIcon(CareSymbol.HOSPITAL,Modifier.size(32.dp),CareGreen.copy(alpha = .65f))
    }
}

fun validCommonsPhoto(photo: HospitalPhoto): Boolean = runCatching {
    val image = URI(photo.url);val source = URI(photo.sourceUrl);val license = URI(photo.licenseUrl)
    image.scheme == "https" && image.host == "upload.wikimedia.org" && image.userInfo == null &&
        source.scheme == "https" && source.host == "commons.wikimedia.org" && source.userInfo == null &&
        license.scheme == "https" && license.host in setOf("creativecommons.org","www.creativecommons.org") && license.userInfo == null &&
        photo.author.isNotBlank() && (photo.license.startsWith("CC BY ") || photo.license.startsWith("CC BY-SA ") ||
            photo.license in setOf("CC0","CC0 1.0","Public domain"))
}.getOrDefault(false)

@Composable
private fun ExternalLink(label: String,url: String) {
    val context = LocalContext.current
    TextButton(onClick = {
        try { context.startActivity(Intent(Intent.ACTION_VIEW,url.toUri()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
        catch (_: ActivityNotFoundException) { }
        catch (_: SecurityException) { }
    },contentPadding = PaddingValues(0.dp)) { Text(label,fontSize = 12.sp,color = CareGreen) }
}
