package com.example.vedaahar.care

import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import retrofit2.Response

class MapTilerCityResolverTest {
    private fun city(name:String="Fixture",lat:Double=24.5,lon:Double=73.5,kind:String="city") =
        CityFeature(listOf(lon,lat),1.0,listOf("place"),"$name, Fixture state, India",name,
            properties=CityProperties(kind,"in","place"))
    @Test fun cityOutranksSameNameVillageAndRejectsDifferentFuzzyTown(){
        val resolved=resolvedCity("Fixture, State",listOf(city(),city(lat=29.0,kind="village"),city("Other")))
        assertEquals(24.5,resolved.latitude,0.00001)
    }
    @Test fun equalRemoteCitiesRequireDisambiguation(){
        try{resolvedCity("Fixture",listOf(city(),city(lat=29.0)));fail("Ambiguous")}
        catch(e:FinderFailure){assertEquals(FinderError.AMBIGUOUS,e.kind)}
    }
    @Test fun invalidVirtualAndUnrelatedMatchesAreRejected(){
        for(row in listOf(city().copy(center=listOf(Double.NaN,24.0)),city("Other"),
            city().copy(properties=CityProperties("city","in","virtual_place")),city().copy(relevance=.5))){
            try{resolvedCity("Fixture",listOf(row));fail("Must reject")}
            catch(e:FinderFailure){assertEquals(FinderError.LOCATION,e.kind)}
        }
    }
    @Test fun directResolverKeepsOnlyPersonalMemoryCacheAndRequiresKey()=runBlocking{
        var calls=0
        val api=object:MapTilerCityApi{
            override suspend fun resolve(query:String,key:String,country:String,language:String,types:String,limit:Int,autocomplete:Boolean):Response<CityFeatures>{
                calls++;assertEquals("in",country);assertFalse(autocomplete)
                return Response.success(CityFeatures(listOf(city())))
            }
        }
        val resolver=MapTilerCityResolver(api,"synthetic-key")
        resolver.resolve("Fixture");resolver.resolve("Fixture");assertEquals(1,calls)
        try{MapTilerCityResolver(api,"").resolve("Fixture");fail("Key missing")}
        catch(e:FinderFailure){assertEquals(FinderError.CONFIGURATION,e.kind)}
    }
}
