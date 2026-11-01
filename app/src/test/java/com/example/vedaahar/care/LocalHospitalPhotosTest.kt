package com.example.vedaahar.care

import com.example.vedaahar.network.*
import com.google.gson.Gson
import org.junit.Assert.*
import org.junit.Test

class LocalHospitalPhotosTest {
    private val digest="a".repeat(64)
    private fun photo()=LocalHospitalPhoto("/api/care/discovery/hospital-images/node/90000001/$digest/",
        "node",90000001,"APPROVED",digest,"Synthetic credit","Used with permission",null)
    private fun row()=ExternalHospital(provider="openstreetmap",placeId="osm:node:90000001",name="Synthetic fixture",
        latitude=24.59,longitude=73.69,listingType="EXTERNAL_PUBLIC",localPhoto=photo())

    @Test fun approvedPhotoResolvesOnlyAgainstConfiguredDiscoveryOrigin(){
        assertEquals("https://backend.example/api/care/discovery/hospital-images/node/90000001/$digest/",
            localHospitalPhotoUrl(row(),"https://backend.example/"))
    }
    @Test fun mismatchedTypeIdStatusAndMissingCreditDoNotRequestAnImage(){
        val row=row()
        for(photo in listOf(photo().copy(osmType="way"),photo().copy(osmId=90000002),photo().copy(approvalStatus="DRAFT"),
            photo().copy(attribution=""),photo().copy(sha256="0"),photo().copy(license=""))){
            assertNull(localHospitalPhotoUrl(row.copy(localPhoto=photo),"https://backend.example/"))
        }
    }
    @Test fun arbitraryHostsSchemesPathsAndQueryStringsAreRejected(){
        for(url in listOf("https://stock.example/photo.jpg","//stock.example/photo.jpg","file:///private.jpg",
            "/api/care/discovery/hospital-images/node/90000001/$digest/?file=../private",
            "/api/care/discovery/hospital-images/node/90000001/%2e%2e/")){
            assertNull(localHospitalPhotoUrl(row().copy(localPhoto=photo().copy(url=url)),"https://backend.example/"))
        }
        assertNull(localHospitalPhotoUrl(row(),"https://user:secret@backend.example/"))
    }
    @Test fun optionalLicenseLinkMustBeSafeHttps(){
        assertTrue(safePhotoLicenseUrl("https://creativecommons.org/licenses/by/4.0/"))
        assertFalse(safePhotoLicenseUrl("javascript:alert(1)"))
        assertFalse(safePhotoLicenseUrl("https://user:secret@example.test/"))
        assertNull(localHospitalPhotoUrl(row().copy(localPhoto=photo().copy(licenseUrl="javascript:alert(1)")),"https://backend.example/"))
    }
    @Test fun oldDiscoveryResponsesRemainValidWithNoLocalPhoto(){
        val old=Gson().fromJson("""{"provider":"openstreetmap","place_id":"osm:node:90000001","name":"Synthetic fixture","latitude":24.59,"longitude":73.69,"listing_type":"EXTERNAL_PUBLIC","booking_enabled":false,"photo":null}""",ExternalHospital::class.java)
        assertTrue(old.valid());assertNull(old.localPhoto);assertNull(localHospitalPhotoUrl(old,"https://backend.example/"))
    }
    @Test fun internalOrBookableRowsDoNotRequestLocalImages(){
        assertNull(localHospitalPhotoUrl(row().copy(bookingEnabled=true),"https://backend.example/"))
        assertNull(localHospitalPhotoUrl(row().copy(provider="internal"),"https://backend.example/"))
    }
}
