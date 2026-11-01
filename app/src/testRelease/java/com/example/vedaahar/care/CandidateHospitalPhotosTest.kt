package com.example.vedaahar.care

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.ExternalHospital
import org.junit.Assert.*
import org.junit.Test

class CandidateHospitalPhotosTest {
    @Test fun releaseNeverResolvesUnapprovedCandidatesEvenForExactIds() {
        assertFalse(BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW)
        for(id in listOf("osm:node:6734493685","osm:node:7686699318")) {
            val row=ExternalHospital(provider="openstreetmap",placeId=id,name="Synthetic name",latitude=24.59,
                longitude=73.69,listingType="EXTERNAL_PUBLIC")
            assertNull(candidateHospitalPhoto(row))
            assertNull(localHospitalPhotoUrl(row,"https://backend.example/"))
        }
    }
}
