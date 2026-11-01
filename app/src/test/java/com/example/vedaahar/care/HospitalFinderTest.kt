package com.example.vedaahar.care

import com.example.vedaahar.network.*
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.*
import org.junit.Assert.*
import retrofit2.Response

@OptIn(ExperimentalCoroutinesApi::class)
class HospitalFinderTest {
    @Before fun setup() { Dispatchers.setMain(UnconfinedTestDispatcher()) }
    @After fun cleanup() { Dispatchers.resetMain() }
    private fun row(id: String = "osm:node:1",km: Double = 1.0) = ExternalHospital("openstreetmap",id,"Synthetic Ayurveda clinic",
        "Fixture city","Fixture state","Fixture address",24.59,73.69,km,"EXTERNAL_PUBLIC",false)
    private class Fake : HospitalDiscoveryApi {
        var calls = 0
        var handler: suspend (String) -> Response<HospitalDiscoveryResponse> = { Response.success(HospitalDiscoveryResponse(provider="openstreetmap_overpass")) }
        override suspend fun search(location: String,latitude: Double,longitude: Double): Response<HospitalDiscoveryResponse> { calls++;return handler(location) }
    }
    private fun repository(api: HospitalDiscoveryApi) = HospitalFinderRepository(api,CityLocationResolver { DiscoveryLocation(it,24.59,73.69) })
    @Test fun strictPublicExternalContractRejectsInternalAndBookableRows() = runTest {
        val api=Fake();api.handler={ Response.success(HospitalDiscoveryResponse(provider="openstreetmap_overpass",results=listOf(
            row("1"),row().copy(provider="internal"),row().copy(bookingEnabled=true),row().copy(listingType="VERIFIED"),row().copy(latitude=Double.NaN),row()))) }
        assertEquals(listOf("osm:node:1"),repository(api).search("Fixture").results.map { it.placeId })
    }
    @Test fun sortsDistancesAndDeduplicatesRealProviderIds() = runTest {
        val api=Fake();api.handler={ Response.success(HospitalDiscoveryResponse(provider="openstreetmap_overpass",results=listOf(row("osm:node:2",2.0),row(),row()))) }
        assertEquals(listOf("osm:node:1","osm:node:2"),repository(api).search("Fixture").results.map { it.placeId })
    }
    @Test fun invalidInputNeverCallsBackend() {
        val api=Fake();val model=HospitalFinderViewModel(repository(api))
        for (value in listOf("","x","123","City\u0000")) { model.search(value);assertEquals(FinderError.INPUT,model.state.value.error) }
        assertEquals(0,api.calls)
    }
    @Test fun retryUsesSameQueryAndClearCancelsOldResults() = runTest {
        val api=Fake();api.handler={ throw java.io.IOException("PRIVATE_ERROR") }
        val model=HospitalFinderViewModel(repository(api));model.search("Fixture")
        assertEquals(FinderError.OFFLINE,model.state.value.error)
        api.handler={ Response.success(HospitalDiscoveryResponse(provider="openstreetmap_overpass",results=listOf(row()))) }
        model.retry();assertEquals(1,model.state.value.results.size);model.clear()
        assertFalse(model.state.value.searched);assertTrue(model.state.value.results.isEmpty())
    }
    @Test fun oldResponseCannotReplaceNewLocationAfterCancellation() = runTest {
        val api=Fake();api.handler={ query -> if(query=="Old city") delay(1000);Response.success(HospitalDiscoveryResponse(
            location=DiscoveryLocation(query),provider="openstreetmap_overpass")) }
        val model=HospitalFinderViewModel(repository(api));model.search("Old city");model.search("New city")
        advanceUntilIdle();assertEquals("New city",model.state.value.location)
    }
    @Test fun providerFailuresDistinguishLocationRateLimitAndConfiguration() = runTest {
        for ((code,status,kind) in listOf(Triple("LOCATION_NOT_FOUND",422,FinderError.LOCATION),
            Triple("LOCATION_AMBIGUOUS",422,FinderError.AMBIGUOUS),Triple("DAILY_LIMIT",429,FinderError.RATE),
            Triple("GEOCODING_NOT_CONFIGURED",503,FinderError.CONFIGURATION),Triple("PROVIDER_UNAVAILABLE",503,FinderError.SERVER))) {
            val api=Fake();api.handler={ Response.error(status,"""{"code":"$code","detail":"PRIVATE_PROVIDER_BODY"}""".toResponseBody("application/json".toMediaType())) }
            val model=HospitalFinderViewModel(repository(api));model.search("Fixture")
            assertEquals(kind,model.state.value.error);assertTrue(model.state.value.results.isEmpty())
        }
    }
    @Test fun directionsUsesSelectedCoordinatesWithoutApiKey() {
        val url=hospitalDirectionsUrl(row())!!
        assertTrue(url.contains("destination=24.5900000,73.6900000"));assertFalse(url.contains("key="))
        assertNotEquals(url,hospitalDirectionsUrl(row().copy(latitude=26.9)))
        assertNull(hospitalDirectionsUrl(row().copy(longitude=null)))
    }
    @Test fun imageUrlAndAttributionRequireWikimediaAndOpenLicenseHosts() {
        val valid=HospitalPhoto("https://upload.wikimedia.org/photo.jpg","Fixture author","CC BY-SA 4.0",
            "https://creativecommons.org/licenses/by-sa/4.0/","https://commons.wikimedia.org/wiki/File:Photo.jpg")
        assertTrue(validCommonsPhoto(valid));assertFalse(validCommonsPhoto(valid.copy(url="https://random.test/stock.jpg")))
        assertFalse(validCommonsPhoto(valid.copy(author="")));assertFalse(validCommonsPhoto(valid.copy(licenseUrl="javascript:alert(1)")))
    }
}
