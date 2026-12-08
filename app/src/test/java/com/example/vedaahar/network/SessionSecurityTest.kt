package com.example.vedaahar.network

import android.content.SharedPreferences
import com.example.vedaahar.auth.AuthRepository
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.network.dto.*
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test
import retrofit2.Response
import java.lang.reflect.Proxy
import java.io.File
import java.io.IOException
import java.security.GeneralSecurityException
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

private class TestKeys:CredentialKeys {
    var value:SecretKey?=null
    var rejectWrites=false
    override fun key(create:Boolean):SecretKey {
        if(create&&rejectWrites) throw GeneralSecurityException("Keystore write unavailable")
        if(value==null&&create) value=KeyGenerator.getInstance("AES").apply {init(256)}.generateKey()
        return value ?: throw GeneralSecurityException("Key unavailable")
    }
    override fun reset(){value=null}
}

/** Only the SharedPreferences contract is faked; cipher/tag verification is real JCE. */
private class MemoryPreferences {
    val values=mutableMapOf<String,Any?>()
    private val listeners=mutableListOf<SharedPreferences.OnSharedPreferenceChangeListener>()
    val preferences:SharedPreferences=Proxy.newProxyInstance(javaClass.classLoader,arrayOf(SharedPreferences::class.java)) {_,method,args->
        when(method.name) {
            "getString"->values[args!![0]]?:args[1]
            "contains"->values.containsKey(args!![0])
            "getLong"->values[args!![0]]?:args[1]
            "getAll"->values.toMap()
            "registerOnSharedPreferenceChangeListener"->{listeners.add(args!![0] as SharedPreferences.OnSharedPreferenceChangeListener);null}
            "unregisterOnSharedPreferenceChangeListener"->{listeners.remove(args!![0]);null}
            "edit"->editor()
            else->throw UnsupportedOperationException(method.name)
        }
    } as SharedPreferences
    private fun editor():SharedPreferences.Editor {
        val changes=mutableMapOf<String,Any?>();var clear=false
        lateinit var editor:SharedPreferences.Editor
        editor=Proxy.newProxyInstance(javaClass.classLoader,arrayOf(SharedPreferences.Editor::class.java)) {_,method,args->
            when(method.name) {
                "putString","putLong"->{changes[args!![0] as String]=args[1];editor}
                "remove"->{changes[args!![0] as String]=null;editor}
                "clear"->{clear=true;editor}
                "apply","commit"->{if(clear)values.clear();values.putAll(changes);listeners.toList().forEach {it.onSharedPreferenceChanged(preferences,null)};true}
                else->throw UnsupportedOperationException(method.name)
            }
        } as SharedPreferences.Editor
        return editor
    }
}

class SessionSecurityTest {
    private val memory=MemoryPreferences()
    private val keys=TestKeys()
    private val erased=mutableListOf<String?>()
    private fun store(namespace:String="patient")=AuthTokenStore(memory.preferences,namespace,CredentialCipher(keys),{erased.add(it)})

    @Test fun ciphertextSurvivesRecreationWithoutPlaintextCredentials() {
        store().saveTokens("synthetic-access-secret","synthetic-refresh-secret")
        assertTrue(store().hasTokens())
        assertTrue(store().getAccessToken()=="synthetic-access-secret")
        assertFalse(memory.values.toString().contains("synthetic-access-secret"))
        assertFalse(memory.values.toString().contains("synthetic-refresh-secret"))
    }
    @Test fun cipherUsesRandomIvAndAuthenticatesAccountNamespace() {
        val cipher=CredentialCipher(keys)
        val first=cipher.seal("secret","patient" );val second=cipher.seal("secret","patient")
        assertTrue(first!=second);assertTrue(cipher.open(first,"patient")=="secret")
        try {cipher.open(first,"doctor");fail("Wrong namespace must fail")}catch(_:GeneralSecurityException){}
    }
    @Test fun missingKeystoreKeyFailsClosedAndCanAuthenticateAgain() {
        val store=store();store.saveTokens("a","r");val epoch=store.sessionEpoch()
        keys.reset();assertFalse(store.hasTokens());assertTrue(store.sessionEpoch()!=epoch);assertTrue(erased.isNotEmpty())
        store.saveTokens("new","new-refresh");assertTrue(store.hasTokens())
    }
    @Test fun failedKeystoreWriteStillClearsLogoutAndShowsUnconfirmedRevocation() {
        val store=store();store.saveTokens("a","r");keys.rejectWrites=true
        store.clear();assertFalse(store.hasTokens());assertTrue(store.hasUnconfirmedStorageReset())
        assertTrue(erased.contains("a"))
    }
    @Test fun corruptedCiphertextClearsSessionAndInvalidatesCallbacks() {
        val store=store();store.saveTokens("a","r");val captured=store.snapshot()
        memory.values["sealed_credentials_v1"]="1:corrupted:invalid"
        assertFalse(store.hasTokens());assertFalse(store.replace(captured,"late","r"));assertTrue(erased.isNotEmpty())
        assertTrue(store.hasUnconfirmedStorageReset())
    }
    @Test fun copyingVaultBetweenRolesCannotAuthenticate() {
        store().saveTokens("patient-access","patient-refresh")
        assertFalse(store("doctor").hasTokens())
    }
    @Test fun legacyPlaintextIsDiscardedWithoutAdoption() {
        memory.values["access_token"]="legacy-access";memory.values["refresh_token"]="legacy-refresh"
        assertFalse(store().hasTokens());assertFalse(memory.values.containsKey("access_token"));assertTrue(erased.isNotEmpty())
        assertTrue(store().pendingRevocations()==listOf("legacy-refresh"))
        assertFalse(memory.values.toString().contains("legacy-refresh"))
    }
    @Test fun logoutQueuesEncryptedRevocationAndLateRefreshCannotRestoreSession() {
        val store=store();store.saveTokens("a","r");val captured=store.snapshot();store.clear()
        assertFalse(store.replace(captured,"late-access","r"));assertFalse(store.hasTokens())
        assertTrue(store.pendingRevocations()==listOf("r"))
        assertFalse(memory.values.toString().contains("\"r\""))
        store.acknowledgeRevocation("r");assertTrue(store.pendingRevocations().isEmpty())
    }
    @Test fun switchingAccountsInvalidatesOldCallbacksAndPurgesOldOwner() {
        val store=store();store.saveTokens("patient-a","refresh-a");val captured=store.snapshot()
        assertTrue(store.replace(captured,"patient-b","refresh-b",true))
        assertFalse(store.clearIfCurrent(captured));assertFalse(store.replace(captured,"late-a","refresh-a"))
        assertTrue(store.getAccessToken()=="patient-b");assertTrue(erased.contains("patient-a"));assertTrue(store.pendingRevocations().contains("refresh-a"))
    }
    @Test fun concurrentLoginCompareAndSwapHasOnlyOneWinner() {
        val store=store();val captured=store.snapshot();val barrier=java.util.concurrent.CyclicBarrier(2)
        val executor=java.util.concurrent.Executors.newFixedThreadPool(2)
        try {
            val futures=(1..2).map {number->executor.submit<Boolean> {barrier.await();store.replace(captured,"a$number","r$number",true)}}
            assertEquals(1,futures.count {it.get(5,java.util.concurrent.TimeUnit.SECONDS)})
        } finally {executor.shutdownNow()}
    }
    @Test fun pendingOutboxCannotSilentlyDropOfflineSessions() {
        val store=store()
        repeat(32) {number->
            assertTrue(store.replace(store.snapshot(),"a$number","r$number",true));store.clear()
        }
        assertEquals(32,store.pendingRevocations().size);assertFalse(store.canStartSession())
        assertFalse(store.replace(store.snapshot(),"overflow","overflow",true))
    }
    @Test fun lateLoginAfterLogoutCannotRestorePatient()=runTest {
        val store=store();val api=object:AuthApi {
            override suspend fun login(request:AuthRequest):Response<AuthResponse> {
                store.clear();return Response.success(AuthResponse("late-access","late-refresh",null))
            }
            override suspend fun register(request:AuthRequest):Response<AuthResponse> = throw IOException()
            override suspend fun refresh(request:TokenRefreshRequest):Response<TokenRefreshResponse> = throw IOException()
        }
        assertTrue(AuthRepository(api,store).login("synthetic@example.invalid","synthetic") is AgenticApiResult.Error)
        assertFalse(store.hasTokens())
    }
    @Test fun restoreNetworkFailureKeepsEncryptedSessionWithoutGrantingAccess()=runTest {
        val store=store();store.saveTokens("a","r")
        val api=object:AuthApi {
            override suspend fun login(request:AuthRequest):Response<AuthResponse> = throw IOException()
            override suspend fun register(request:AuthRequest):Response<AuthResponse> = throw IOException()
            override suspend fun refresh(request:TokenRefreshRequest):Response<TokenRefreshResponse> = throw IOException()
        }
        assertTrue(AuthRepository(api,store).refreshSession() is AgenticApiResult.Error);assertTrue(store.hasTokens())
    }
    @Test fun logoutUsesActualRetrofitTransportAndDoesNotFollowRedirects()=runTest {
        val server=MockWebServer();server.start()
        try {
            val api=ApiClient.createAuthApiService(server.url("/").toString(),SessionLogoutApi::class.java)
            server.enqueue(MockResponse().setResponseCode(204))
            assertEquals(204,api.logout(TokenRefreshRequest("synthetic-only")).code())
            val request=server.takeRequest(3,java.util.concurrent.TimeUnit.SECONDS)!!
            assertEquals("/api/auth/logout/",request.path);assertNull(request.getHeader("Authorization"))
            server.enqueue(MockResponse().setResponseCode(307).setHeader("Location",server.url("/unexpected")))
            assertEquals(307,api.logout(TokenRefreshRequest("synthetic-only")).code());assertEquals(2,server.requestCount)
        } finally {server.shutdown()}
    }
    @Test fun credentialsExcludedFromCloudBackupAndDeviceTransfer() {
        for(path in listOf("src/main/res/xml/backup_rules.xml","src/main/res/xml/data_extraction_rules.xml")) {
            val document=javax.xml.parsers.DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File(path))
            val exclusions=document.getElementsByTagName("exclude")
            for(name in listOf(AuthTokenStore.PATIENT,AuthTokenStore.DOCTOR)) {
                val matches=(0 until exclusions.length).map{exclusions.item(it) as org.w3c.dom.Element}
                    .filter{it.getAttribute("domain")=="sharedpref"&&it.getAttribute("path")=="$name.xml"}
                assertEquals(if(path.contains("data_extraction")) 2 else 1,matches.size)
            }
        }
    }
    @Test fun offlineLogoutOutboxSurvivesRestartAndOnlyAcknowledgesServerConfirmation()=runTest {
        val store=store();store.saveTokens("a","r");store.clear()
        val offline=object:SessionLogoutApi {override suspend fun logout(request:TokenRefreshRequest):Response<Unit> = throw IOException()}
        assertFalse(SessionRevocations.drain(store,offline));assertFalse(store.hasTokens())
        val recreated=store();assertEquals(1,recreated.pendingRevocations().size)
        val online=object:SessionLogoutApi {override suspend fun logout(request:TokenRefreshRequest):Response<Unit> = Response.success<Unit>(204,null)}
        assertTrue(SessionRevocations.drain(recreated,online));assertTrue(recreated.pendingRevocations().isEmpty())
    }
}
