package com.example.vedaahar.care

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.ExternalHospital
import org.junit.Assert.*
import org.junit.Test

class CandidateHospitalPhotosTest {
    private fun row(id: String = "osm:node:6734493685", name: String = "Synthetic name") = ExternalHospital(
        provider="openstreetmap",placeId=id,name=name,latitude=24.59,longitude=73.69,listingType="EXTERNAL_PUBLIC")

    @Test fun explicitDebugFlagControlsExactIdMappingWithoutChangingApproval() {
        val row=row()
        val candidate=candidateHospitalPhoto(row)
        assertEquals(BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW,candidate!=null)
        if(candidate!=null) assertEquals("file:///android_asset/hospital-candidates/node_6734493685.jpg",candidate.assetUrl)
        assertNull(row.localPhoto)
        assertNull(localHospitalPhotoUrl(row,"https://backend.example/"))
        assertFalse(row.bookingEnabled)
    }

    @Test fun secondCandidateAlwaysRetainsUnverifiedIdentity() {
        val candidate=candidateHospitalPhoto(row("osm:node:7686699318"))
        assertEquals(BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW,candidate?.identityUnverified==true)
    }

    @Test fun namesAndDifferentElementTypesCannotAcquireCandidatePhotos() {
        for(id in listOf("osm:node:1","osm:way:6734493685","osm:relation:7686699318","osm:node:06734493685"))
            assertNull(candidateHospitalPhoto(row(id,"Madan Mohan Malvia Government Ayurveda College and Hospital")))
    }

    @Test fun internalBookableOrInvalidRowsCannotAcquireCandidatePhotos() {
        val row=row()
        for(invalid in listOf(row.copy(provider="internal"),row.copy(bookingEnabled=true),row.copy(latitude=Double.NaN),row.copy(listingType="VERIFIED")))
            assertNull(candidateHospitalPhoto(invalid))
    }
}
