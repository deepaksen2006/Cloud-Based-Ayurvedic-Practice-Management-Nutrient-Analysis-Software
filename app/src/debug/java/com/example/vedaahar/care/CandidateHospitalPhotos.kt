package com.example.vedaahar.care

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.ExternalHospital

/** Explicit local preview. Keys are canonical OSM identities, never facility names. */
internal fun candidateHospitalPhoto(hospital: ExternalHospital): CandidateHospitalPhoto? {
    if (!BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW || !hospital.valid()) return null
    return when (hospital.placeId) {
        "osm:node:6734493685" -> CandidateHospitalPhoto("file:///android_asset/hospital-candidates/node_6734493685.jpg", false)
        "osm:node:7686699318" -> CandidateHospitalPhoto("file:///android_asset/hospital-candidates/node_7686699318.jpg", true)
        else -> null
    }
}
