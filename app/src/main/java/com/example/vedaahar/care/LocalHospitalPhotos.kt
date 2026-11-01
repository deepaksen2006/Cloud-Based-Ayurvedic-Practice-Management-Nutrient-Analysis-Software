package com.example.vedaahar.care

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.ExternalHospital
import java.net.URI

/** Images can come only from the configured discovery origin and this exact OSM identity endpoint. */
fun localHospitalPhotoUrl(hospital: ExternalHospital,baseUrl: String): String? = runCatching {
    if(!hospital.valid())return null
    val photo=hospital.localPhoto ?: return null
    if(photo.approvalStatus!="APPROVED" || photo.osmType !in setOf("node","way","relation") || photo.osmId<=0 ||
        hospital.placeId!="osm:${photo.osmType}:${photo.osmId}" || !photo.sha256.matches(Regex("[a-f0-9]{64}")) ||
        photo.attribution.isBlank() || photo.license.isBlank() || photo.attribution.any { it.isISOControl() } ||
        photo.licenseUrl?.let { it.isNotBlank()&&!safePhotoLicenseUrl(it) }==true) return null
    val expected="/api/care/discovery/hospital-images/${photo.osmType}/${photo.osmId}/${photo.sha256}/"
    if(photo.url!=expected)return null
    val base=URI(baseUrl)
    if(base.host.isNullOrBlank() || base.userInfo!=null || base.query!=null || base.fragment!=null ||
        base.scheme !in setOf("https","http") || (!BuildConfig.DEBUG&&base.scheme!="https"))return null
    base.resolve(expected).toASCIIString()
}.getOrNull()

fun safePhotoLicenseUrl(value: String): Boolean = runCatching {
    val url=URI(value)
    url.scheme=="https"&&!url.host.isNullOrBlank()&&url.userInfo==null&&url.query==null&&url.fragment==null
}.getOrDefault(false)
