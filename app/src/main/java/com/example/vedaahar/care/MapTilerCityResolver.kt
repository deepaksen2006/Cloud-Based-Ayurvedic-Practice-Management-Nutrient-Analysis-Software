package com.example.vedaahar.care

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.DiscoveryLocation
import com.google.gson.annotations.SerializedName
import kotlinx.coroutines.CancellationException
import okhttp3.OkHttpClient
import retrofit2.Response
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.*
import java.io.IOException
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.math.*

fun interface CityLocationResolver { suspend fun resolve(query: String): DiscoveryLocation }
interface MapTilerCityApi {
    @GET("geocoding/{query}.json")
    suspend fun resolve(@Path("query") query: String,@Query("key") key: String,
        @Query("country") country: String = "in",@Query("language") language: String = "en",
        @Query("types") types: String = "place,municipality,municipal_district,locality,neighbourhood",
        @Query("limit") limit: Int = 5,@Query("autocomplete") autocomplete: Boolean = false): Response<CityFeatures>
}
data class CityFeatures(val features: List<CityFeature> = emptyList())
data class CityProperties(@SerializedName("place_designation") val designation: String? = null,
    @SerializedName("country_code") val country: String? = null,val kind: String? = null)
data class CityFeature(val center: List<Double>? = null,val relevance: Double = 0.0,
    @SerializedName("place_type") val types: List<String> = emptyList(),
    @SerializedName("place_name") val label: String = "",val text: String = "",
    @SerializedName("matching_text") val matching: String? = null,val properties: CityProperties? = null)

fun resolvedCity(query: String,features: List<CityFeature>): DiscoveryLocation {
    fun letters(value: String) = value.lowercase(Locale.ROOT).filter(Char::isLetterOrDigit)
    val requested = letters(query.substringBefore(','))
    fun rank(f: CityFeature) = when(f.properties?.designation) { "city","town" -> 3; "village","hamlet" -> 1; else -> 2 }
    val candidates = features.filter { f ->
        val p=f.center
        p!=null&&p.size==2&&p.all(Double::isFinite)&&p[1] in 6.0..38.0&&p[0] in 68.0..98.0&&
            f.relevance.isFinite()&&f.relevance in .7..1.0&&f.types.any { it in setOf("place","municipality","municipal_district","locality","neighbourhood") }&&
            f.properties?.kind!="virtual_place"&&f.properties?.country in setOf(null,"in")&&
            listOf(f.text,f.matching.orEmpty()).map(::letters).any { it.isNotEmpty()&&(requested.startsWith(it)||it.startsWith(requested)) }
    }.sortedWith(compareByDescending<CityFeature>{it.relevance}.thenByDescending(::rank))
    val best=candidates.firstOrNull()?:throw FinderFailure(FinderError.LOCATION)
    val p=best.center!!
    val ambiguous=candidates.drop(1).any {
        val b=it.center!!
        val x=Math.toRadians(p[1]);val y=Math.toRadians(b[1]);val dlon=Math.toRadians(b[0]-p[0])
        val km=6371.0088*2*asin(min(1.0,sqrt(sin((y-x)/2).pow(2)+cos(x)*cos(y)*sin(dlon/2).pow(2))))
        rank(it)==rank(best)&&abs(it.relevance-best.relevance)<.05&&km>50
    }
    if(ambiguous)throw FinderFailure(FinderError.AMBIGUOUS)
    return DiscoveryLocation(best.label.ifBlank { best.text },p[1],p[0])
}

class MapTilerCityResolver(private val api: MapTilerCityApi,private val key: String): CityLocationResolver {
    private val cache=linkedMapOf<String,Pair<Long,DiscoveryLocation>>()
    private var lastLookup = 0L
    override suspend fun resolve(query: String): DiscoveryLocation {
        if(key.isBlank())throw FinderFailure(FinderError.CONFIGURATION)
        val cacheKey=query.lowercase(Locale.ROOT)
        synchronized(cache){cache[cacheKey]?.takeIf{System.currentTimeMillis()-it.first<600_000}?.let{return it.second}}
        synchronized(cache){
            val now=System.currentTimeMillis()
            if(now-lastLookup<1000)throw FinderFailure(FinderError.RATE)
            lastLookup=now
        }
        try {
            val response=api.resolve(query,key)
            if(!response.isSuccessful)throw FinderFailure(when(response.code()){
                401,403->FinderError.CONFIGURATION;429->FinderError.RATE;else->FinderError.SERVER})
            val result=resolvedCity(query,response.body()?.features.orEmpty())
            synchronized(cache){
                if(cache.size>=8)cache.remove(cache.keys.first())
                cache[cacheKey]=System.currentTimeMillis() to result
            }
            return result
        }catch(cancelled:CancellationException){throw cancelled}
        catch(error:FinderFailure){throw error}
        catch(_:IOException){throw FinderFailure(FinderError.OFFLINE)}
        catch(_:Exception){throw FinderFailure(FinderError.SERVER)}
    }
    companion object {
        val shared: CityLocationResolver by lazy {
            // Public Android key is deliberately restricted and never shares a JWT client.
            val client=OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
                .connectTimeout(8,TimeUnit.SECONDS).readTimeout(12,TimeUnit.SECONDS)
                .addInterceptor { chain->chain.proceed(chain.request().newBuilder().header("User-Agent",MAP_USER_AGENT).build()) }.build()
            val api=Retrofit.Builder().baseUrl("https://api.maptiler.com/").client(client)
                .addConverterFactory(GsonConverterFactory.create()).build().create(MapTilerCityApi::class.java)
            MapTilerCityResolver(api,BuildConfig.MAPTILER_API_KEY)
        }
    }
}
