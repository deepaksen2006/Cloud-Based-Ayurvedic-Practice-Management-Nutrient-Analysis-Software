package com.example.vedaahar.network

import com.google.gson.annotations.SerializedName
import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Query

interface HospitalDiscoveryApi {
    @GET("api/care/discovery/hospitals/")
    suspend fun search(@Query("location") location: String,@Query("latitude") latitude: Double,
        @Query("longitude") longitude: Double): Response<HospitalDiscoveryResponse>
}

data class DiscoveryLocation(val label: String = "",val latitude: Double = Double.NaN,val longitude: Double = Double.NaN)
data class HospitalDiscoveryResponse(
    val location: DiscoveryLocation? = null, val provider: String = "", val count: Int = 0,
    val results: List<ExternalHospital> = emptyList(), val cached: Boolean = false,
    val truncated: Boolean = false, @SerializedName("fetched_at") val fetchedAt: String = ""
)
data class ExternalHospital(
    val provider: String = "", @SerializedName("place_id") val placeId: String = "", val name: String = "",
    val city: String = "", val state: String = "", val address: String = "",
    val latitude: Double? = null, val longitude: Double? = null,
    @SerializedName("distance_km") val distanceKm: Double? = null,
    @SerializedName("listing_type") val listingType: String = "",
    @SerializedName("booking_enabled") val bookingEnabled: Boolean = false,
    @SerializedName("source_url") val sourceUrl: String? = null, val photo: HospitalPhoto? = null,
    @SerializedName("local_photo") val localPhoto: LocalHospitalPhoto? = null
) {
    fun valid() = provider == "openstreetmap" && listingType == "EXTERNAL_PUBLIC" && !bookingEnabled &&
        placeId.matches(Regex("osm:(node|way|relation):[1-9][0-9]*")) && name.isNotBlank() && trustedPoint()
    fun trustedPoint() = latitude?.let { it.isFinite() && it in -90.0..90.0 } == true &&
        longitude?.let { it.isFinite() && it in -180.0..180.0 } == true
}
data class HospitalPhoto(val url: String = "", val author: String = "", val license: String = "",
    @SerializedName("license_url") val licenseUrl: String = "", @SerializedName("source_url") val sourceUrl: String = "")

data class LocalHospitalPhoto(val url: String = "",@SerializedName("osm_type") val osmType: String = "",
    @SerializedName("osm_id") val osmId: Long = 0,@SerializedName("approval_status") val approvalStatus: String = "",
    val sha256: String = "",val attribution: String = "",val license: String = "",
    @SerializedName("license_url") val licenseUrl: String? = null)
