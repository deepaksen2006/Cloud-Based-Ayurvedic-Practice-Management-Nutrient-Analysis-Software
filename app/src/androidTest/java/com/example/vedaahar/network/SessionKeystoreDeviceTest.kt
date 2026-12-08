package com.example.vedaahar.network

import android.content.Context
import android.security.keystore.KeyPermanentlyInvalidatedException
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID
import javax.crypto.SecretKey

/** Real AndroidKeyStore provider, isolated UID and uniquely named test preferences. */
@RunWith(AndroidJUnit4::class)
class SessionKeystoreDeviceTest {
    private val app=InstrumentationRegistry.getInstrumentation().targetContext
    private val name="phase5-keystore-${UUID.randomUUID()}"
    private val alias get()="${app.packageName}.auth.v1.$name"
    private val prefs get()=app.getSharedPreferences(name,Context.MODE_PRIVATE)
    private fun store()=AuthTokenStore.forNamespace(app,name)
    @Before fun guard(){
        val expected=if(InstrumentationRegistry.getArguments().getString("phase6Release")=="1")
            "com.vedamrit.releasesecuritytest.phase6" else "com.vedamrit.stabilizationtest.phase5session"
        check(app.packageName==expected)
    }
    @After fun clean(){app.deleteSharedPreferences(name);AndroidCredentialKeys(alias).reset()}

    @Test fun keystoreKeyIsNonExportableAndStoredCredentialsAreCiphertext() {
        val store=store();store.saveTokens("synthetic-device-access-secret","synthetic-device-refresh-secret")
        assertNull(AndroidCredentialKeys(alias).key(false).encoded)
        val file=File(app.applicationInfo.dataDir,"shared_prefs/$name.xml")
        assertTrue(file.isFile)
        assertFalse(file.readText().contains("synthetic-device-access-secret"));assertFalse(file.readText().contains("synthetic-device-refresh-secret"))
        assertTrue(AuthTokenStore.forNamespace(app,name).hasTokens())
    }
    @Test fun deletingKeystoreKeyMakesRestoredCiphertextUnusable() {
        val store=store();store.saveTokens("a","r");val captured=store.snapshot()
        AndroidCredentialKeys(alias).reset()
        assertFalse(store.hasTokens());assertFalse(store.replace(captured,"late","r"))
        store.saveTokens("new-access","new-refresh");assertTrue(store.hasTokens())
    }
    @Test fun permanentInvalidationFailsClosedWithoutPlaintextFallback() {
        store().saveTokens("a","r")
        val invalidated=object:CredentialKeys {
            override fun key(create:Boolean):SecretKey=throw KeyPermanentlyInvalidatedException()
            override fun reset(){}
        }
        val broken=AuthTokenStore(prefs,"synthetic-invalidated",CredentialCipher(invalidated))
        assertFalse(broken.hasTokens());assertFalse(prefs.contains("sealed_credentials_v1"))
    }
    @Test fun corruptedVaultSignsOutAndRotatesEpoch() {
        val store=store();store.saveTokens("a","r");val old=store.sessionEpoch()
        prefs.edit().putString("sealed_credentials_v1","damaged-envelope").commit()
        assertFalse(store.hasTokens());assertTrue(old!=store.sessionEpoch())
    }
    @Test fun legacyPlaintextUpgradeRequiresFreshAuthentication() {
        prefs.edit().putString("access_token","legacy").putString("refresh_token","legacy-refresh").commit()
        assertFalse(store().hasTokens());assertFalse(prefs.contains("access_token"));assertFalse(prefs.contains("refresh_token"))
    }
    @Test fun lateRefreshCannotUndoLogoutAcrossStoreInstances() {
        val store=store();store.saveTokens("a","r");val captured=store.snapshot()
        AuthTokenStore.forNamespace(app,name).clear()
        assertFalse(store.replace(captured,"late","r"));assertFalse(store.hasTokens())
    }
    @Test fun roleStoresUseDifferentKeysAndDoNotShareCredentials() {
        val otherName="$name-doctor"
        try {
            store().saveTokens("patient","patient-refresh")
            val doctor=AuthTokenStore.forNamespace(app,otherName);doctor.saveTokens("doctor","doctor-refresh")
            doctor.clear();assertTrue(store().getAccessToken()=="patient")
            assertTrue(store().getRefreshToken()=="patient-refresh")
        } finally {app.deleteSharedPreferences(otherName);AndroidCredentialKeys("${app.packageName}.auth.v1.$otherName").reset()}
    }
    @Test fun logoutErasesOnlyTheOldPatientPartitionAndPrivateArtifacts() {
        val base=com.example.vedaahar.BuildConfig.AGENTIC_API_BASE_URL
        val ownerA="${base.trimEnd('/')}|915001";val ownerB="${base.trimEnd('/')}|915002"
        val cacheName="$name-cache"
        val first=PatientSession.preferences(app,cacheName,ownerA)!!
        val second=PatientSession.preferences(app,cacheName,ownerB)!!
        val payload=okio.ByteString.of(*"{\"user_id\":915001}".toByteArray()).base64Url().trimEnd('=')
        val access="synthetic.$payload.fixture"
        val hash=java.security.MessageDigest.getInstance("SHA-256").digest(ownerA.toByteArray()).joinToString(""){"%02x".format(it)}
        val artifact=File(app.noBackupFilesDir,"patient_approved_reports/$hash/$name.pdf")
        try {
            first.edit().putString("synthetic","old account").commit();second.edit().putString("synthetic","other account").commit()
            artifact.parentFile!!.mkdirs();artifact.writeText("synthetic private artifact")
            val store=AuthTokenStore(prefs,"synthetic-owner",CredentialCipher(AndroidCredentialKeys(alias)),{SessionCacheCleaner.clear(app,it)})
            store.saveTokens(access,"synthetic-refresh");store.clear()
            assertTrue(first.all.isEmpty());assertTrue(second.getString("synthetic",null)=="other account");assertFalse(artifact.exists())
        } finally {first.edit().clear().commit();second.edit().clear().commit();artifact.delete()}
    }
}
