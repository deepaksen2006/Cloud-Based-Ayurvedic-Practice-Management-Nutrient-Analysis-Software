package com.example.vedaahar.care

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import androidx.core.net.toUri
import com.example.vedaahar.network.ExternalHospital
import java.util.Locale

fun hospitalDirectionsUrl(hospital: ExternalHospital): String? = if (!hospital.trustedPoint()) null else
    String.format(Locale.US, "https://www.google.com/maps/dir/?api=1&destination=%.7f,%.7f", hospital.latitude, hospital.longitude)

/** No API key; Android resolves an external Maps/browser intent only after a tap. */
fun openHospitalDirections(context: Context, hospital: ExternalHospital): Boolean {
    val url = hospitalDirectionsUrl(hospital) ?: return false
    val intent = Intent(Intent.ACTION_VIEW, url.toUri()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    try { context.startActivity(Intent(intent).setPackage("com.google.android.apps.maps")); return true }
    catch (_: ActivityNotFoundException) { }
    catch (_: SecurityException) { }
    return try { context.startActivity(intent); true }
    catch (_: ActivityNotFoundException) { false }
    catch (_: SecurityException) { false }
}
