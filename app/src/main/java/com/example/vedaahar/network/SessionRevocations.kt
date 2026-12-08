package com.example.vedaahar.network

import android.content.Context
import com.example.vedaahar.network.dto.TokenRefreshRequest
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Durable encrypted sign-out outbox; offline sign-out is explicitly pending. */
object SessionRevocations {
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.IO)
    private val mutex=Mutex()
    fun kick(context:Context) {val app=context.applicationContext;scope.launch {flush(app)}}
    suspend fun flush(context:Context):Boolean=mutex.withLock {
        var complete=true
        val api=ApiClient.createAuthApiService(com.example.vedaahar.BuildConfig.AGENTIC_API_BASE_URL,SessionLogoutApi::class.java)
        for(store in listOf(AuthTokenStore(context),AuthTokenStore.forDoctor(context))) {
            if(!drain(store,api)) complete=false
        }
        complete
    }
    internal suspend fun drain(store:AuthTokenStore,api:SessionLogoutApi):Boolean {
        for(refresh in store.pendingRevocations()) {
            val response=try {api.logout(TokenRefreshRequest(refresh))}
                catch(error:CancellationException) {throw error}
                catch (_:java.io.IOException) {return false}
                catch (_:RuntimeException) {return false}
            response.errorBody()?.close()
            if(response.code() in setOf(204,401)) store.acknowledgeRevocation(refresh)
            else return false
        }
        return true
    }
    fun pending(context:Context)=AuthTokenStore(context).pendingRevocations().size+AuthTokenStore.forDoctor(context).pendingRevocations().size
}
