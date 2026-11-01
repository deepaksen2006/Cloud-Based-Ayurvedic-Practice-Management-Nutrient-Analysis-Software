package com.example.vedaahar.booking

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.CreationExtras
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*

class BookingFactory(context: Context) : ViewModelProvider.Factory {
    private val context = context.applicationContext
    override fun <T : ViewModel> create(modelClass: Class<T>, extras: CreationExtras): T {
        require(modelClass.isAssignableFrom(BookingViewModel::class.java))
        val tokens = AuthTokenStore(context)
        val owner = PatientSession.currentKey(context)
        val repository = BookingRepository(
            availability = ApiClient.createAuthApiService(BuildConfig.AGENTIC_API_BASE_URL, BookingAvailabilityApi::class.java),
            patient = ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokens, BookingPatientApi::class.java, owner),
            owner = owner, currentOwner = { PatientSession.currentKey(context) }
        )
        val model = BookingViewModel(repository, PatientBookingPendingStore(context, owner))
        model.observeSession(tokens.observeChanges(model::sessionChanged))
        @Suppress("UNCHECKED_CAST")
        return model as T
    }
}
