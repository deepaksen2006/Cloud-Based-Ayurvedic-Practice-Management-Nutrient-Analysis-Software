package com.example.vedaahar.care

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.IOException

enum class FinderError { INPUT, LOCATION, AMBIGUOUS, OFFLINE, CONFIGURATION, RATE, SERVER }
class FinderFailure(val kind: FinderError): Exception(kind.name)
class HospitalFinderRepository(private val api: HospitalDiscoveryApi,private val geocoder: CityLocationResolver = MapTilerCityResolver.shared) {
    suspend fun search(query: String): HospitalDiscoveryResponse {
        try {
            val center = geocoder.resolve(query)
            val response = api.search(query,center.latitude,center.longitude)
            if (!response.isSuccessful) {
                val code = runCatching { JSONObject(response.errorBody()?.string().orEmpty()).optString("code") }.getOrNull()
                throw FinderFailure(when {
                    code == "LOCATION_AMBIGUOUS" -> FinderError.AMBIGUOUS
                    response.code() == 422 -> FinderError.LOCATION
                    response.code() == 400 -> FinderError.INPUT
                    response.code() == 429 -> FinderError.RATE
                    code in setOf("GEOCODING_NOT_CONFIGURED", "CONFIGURATION_ERROR") -> FinderError.CONFIGURATION
                    else -> FinderError.SERVER
                })
            }
            val body = response.body() ?: throw FinderFailure(FinderError.SERVER)
            if (body.provider != "openstreetmap_overpass") throw FinderFailure(FinderError.SERVER)
            return body.copy(location = center,results = body.results.filter(ExternalHospital::valid).distinctBy { it.placeId }
                .sortedBy { it.distanceKm ?: Double.POSITIVE_INFINITY })
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (error: FinderFailure) { throw error }
        catch (_: IOException) { throw FinderFailure(FinderError.OFFLINE) }
        catch (_: Exception) { throw FinderFailure(FinderError.SERVER) }
    }
}
data class FinderState(val query: String = "", val loading: Boolean = false, val searched: Boolean = false,
    val error: FinderError? = null, val results: List<ExternalHospital> = emptyList(),
    val location: String = "", val cached: Boolean = false, val truncated: Boolean = false)

class HospitalFinderViewModel(private val repository: HospitalFinderRepository = HospitalFinderRepository(
    ApiClient.createAuthApiService(BuildConfig.HOSPITAL_DISCOVERY_API_BASE_URL, HospitalDiscoveryApi::class.java))) : ViewModel() {
    private val mutable = MutableStateFlow(FinderState())
    val state = mutable.asStateFlow()
    private var job: Job? = null
    private var version = 0
    fun search(query: String) {
        job?.cancel(); val request = ++version; val clean = query.trim()
        if (clean.length !in 2..120 || clean.any { it.isISOControl() } || clean.none { it.isLetter() }) {
            mutable.value = FinderState(query = clean, error = FinderError.INPUT); return
        }
        mutable.value = FinderState(query = clean, loading = true, searched = true)
        job = viewModelScope.launch {
            try {
                val result = repository.search(clean)
                if (version == request) mutable.value = FinderState(clean, searched = true,
                    results = result.results, location = result.location?.label.orEmpty(), cached = result.cached,
                    truncated = result.truncated)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: FinderFailure) {
                if (version == request) mutable.value = FinderState(clean, searched = true, error = error.kind)
            }
        }
    }
    fun clear() { job?.cancel(); ++version; mutable.value = FinderState() }
    fun retry() = search(state.value.query)
}
