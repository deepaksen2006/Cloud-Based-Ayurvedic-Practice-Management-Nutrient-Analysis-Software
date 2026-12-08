package com.example.vedaahar.network

import android.content.Context
import android.content.SharedPreferences
import com.example.vedaahar.BuildConfig
import com.google.gson.Gson
import java.util.UUID

class TokenSnapshot(val access: String?,val refresh: String?,val epoch: String?) {
    override fun toString()="TokenSnapshot(redacted)"
    fun matches(other:TokenSnapshot)=access==other.access&&refresh==other.refresh&&epoch==other.epoch
}

interface TokenStorage {
    fun getAccessToken(): String?
    fun getRefreshToken(): String?
    fun hasTokens(): Boolean
    fun saveTokens(accessToken: String, refreshToken: String? = null)
    fun clear()
    fun snapshot()=TokenSnapshot(getAccessToken(),getRefreshToken(),null)
    fun replace(expected:TokenSnapshot,access:String,refresh:String?,newSession:Boolean=false):Boolean {
        if(!expected.matches(snapshot())) return false
        saveTokens(access,refresh);return true
    }
    fun clearIfCurrent(expected:TokenSnapshot):Boolean {
        if(!expected.matches(snapshot())) return false
        clear();return true
    }
}

/** Only ciphertext and a non-secret invalidation epoch are persisted. */
class AuthTokenStore internal constructor(
    private val preferences:SharedPreferences, private val namespace:String, private val cipher:CredentialCipher,
    private val onErase:(String?)->Unit={}, private val onPending:()->Unit={}
):TokenStorage {
    constructor(context:Context):this(context.applicationContext,PATIENT)
    private constructor(context:Context,name:String):this(
        context.getSharedPreferences(name,Context.MODE_PRIVATE),
        "${context.packageName}:$name:${BuildConfig.AGENTIC_API_BASE_URL.trimEnd('/')}",
        CredentialCipher(AndroidCredentialKeys("${context.packageName}.auth.v1.$name")),
        {access->if(name==PATIENT) SessionCacheCleaner.clear(context,access)},
        {SessionRevocations.kick(context)})

    private class Vault(var access:String?=null,var refresh:String?=null,var pending:MutableList<String> = mutableListOf()) {
        override fun toString()="Vault(redacted)"
    }
    private val gson=Gson()
    init {
        synchronized(Lock) {
            // Force a fresh login. Migrate only the old refresh into the encrypted
            // sign-out outbox, so a session issued during a staged upgrade is revoked.
            if(preferences.contains("access_token")||preferences.contains("refresh_token")) {
                val nextEpoch=UUID.randomUUID().toString()
                val legacy=runCatching {preferences.getString("refresh_token",null)}.getOrNull()?.takeIf {it.isNotBlank()&&it.length<=8192}
                val pending=Vault(pending=legacy?.let {mutableListOf(it)} ?: mutableListOf())
                val sealed=runCatching {cipher.seal(gson.toJson(pending),"$namespace:$nextEpoch")}.getOrNull()
                val editor=preferences.edit().clear().putString(EPOCH,nextEpoch)
                if(sealed!=null) editor.putString(BOX,sealed)
                else if(legacy!=null) editor.putLong(RESET_WARNING,warningUntil())
                check(editor.commit())
                onErase(null)
                if(sealed!=null&&legacy!=null) onPending()
            }
        }
    }
    fun sessionEpoch():String=synchronized(Lock) {epoch()}
    private fun epoch():String=runCatching {preferences.getString(EPOCH,null)}.getOrNull() ?: UUID.randomUUID().toString().also {
        check(preferences.edit().putString(EPOCH,it).commit())
    }
    private fun read():Vault {
        return try {
            val box=preferences.getString(BOX,null) ?: return Vault()
            val vault=gson.fromJson(cipher.open(box,"$namespace:${epoch()}"),Vault::class.java)
            require(vault!=null&&vault.pending.size<=MAX_PENDING)
            vault
        } catch (_:Exception) {
            // Missing/restored/invalidated key or corrupted ciphertext: sign out,
            // invalidate callbacks/caches, and require authentication; never plaintext fallback.
            check(preferences.edit().clear().putString(EPOCH,UUID.randomUUID().toString()).putLong(RESET_WARNING,warningUntil()).commit())
            runCatching {cipher.reset()};onErase(null);Vault()
        }
    }
    private fun write(vault:Vault,atEpoch:String=epoch()) {
        val box=cipher.seal(gson.toJson(vault),"$namespace:$atEpoch")
        check(preferences.edit().putString(BOX,box).putString(EPOCH,atEpoch).commit()) {"Secure session storage unavailable"}
    }
    override fun snapshot():TokenSnapshot=synchronized(Lock) {val v=read();TokenSnapshot(v.access,v.refresh,epoch())}
    override fun getAccessToken()=snapshot().access
    override fun getRefreshToken()=snapshot().refresh
    override fun hasTokens()=snapshot().let {!it.access.isNullOrBlank()&&!it.refresh.isNullOrBlank()}
    override fun saveTokens(accessToken:String,refreshToken:String?)=synchronized(Lock) {
        require(accessToken.isNotBlank()&&(refreshToken==null||refreshToken.isNotBlank()))
        val v=read();v.access=accessToken;refreshToken?.let {v.refresh=it};write(v)
    }
    override fun replace(expected:TokenSnapshot,access:String,refresh:String?,newSession:Boolean):Boolean=synchronized(Lock) {
        if(!expected.matches(snapshot())) return false
        require(access.isNotBlank()&&(refresh==null||refresh.isNotBlank()))
        val v=read()
        if(newSession && v.pending.size+(if(v.refresh!=null&&v.refresh!=refresh) 1 else 0)>=MAX_PENDING) return false
        val old=v.access
        if(newSession&&v.refresh!=null&&v.refresh!=refresh) enqueue(v,v.refresh!!)
        v.access=access;refresh?.let {v.refresh=it}
        write(v,if(newSession) UUID.randomUUID().toString() else epoch())
        if(newSession&&old!=null) onErase(old)
        if(v.pending.isNotEmpty()) onPending()
        true
    }
    private fun enqueue(v:Vault,token:String) {
        if(token !in v.pending) {check(v.pending.size<MAX_PENDING){"Finish pending server sign-outs before signing in again"};v.pending.add(token)}
    }
    override fun clear() {
        synchronized(Lock) {
            val v=read();val old=v.access
            v.refresh?.let {enqueue(v,it)};v.access=null;v.refresh=null
            try {write(v,UUID.randomUUID().toString())}
            catch(_:Exception) {
                // A failed Keystore write must still erase active credentials.
                // Lost refresh credentials cannot be remotely revoked here.
                // Retain a non-secret warning for their maximum remaining lifetime.
                check(preferences.edit().clear().putString(EPOCH,UUID.randomUUID().toString()).putLong(RESET_WARNING,warningUntil()).commit())
                runCatching {cipher.reset()}
            }
            onErase(old)
        }
        onPending()
    }
    override fun clearIfCurrent(expected:TokenSnapshot):Boolean=synchronized(Lock) {
        if(!expected.matches(snapshot())) return false
        clear();true
    }
    fun pendingRevocations():List<String> = synchronized(Lock) {read().pending.toList()}
    fun acknowledgeRevocation(token:String)=synchronized(Lock) {val v=read();if(v.pending.remove(token)) write(v)}
    fun canStartSession()=synchronized(Lock) {read().pending.size<MAX_PENDING}
    fun hasUnconfirmedStorageReset():Boolean=runCatching {preferences.getLong(RESET_WARNING,0L)>System.currentTimeMillis()}.getOrDefault(true)
    private fun warningUntil()=System.currentTimeMillis()+14L*24*60*60*1000
    fun observeChanges(onChange:()->Unit):()->Unit {
        val listener=SharedPreferences.OnSharedPreferenceChangeListener {_,_->onChange()}
        preferences.registerOnSharedPreferenceChangeListener(listener)
        return {preferences.unregisterOnSharedPreferenceChangeListener(listener)}
    }
    companion object {
        const val PATIENT="vedaahar_django_jwt"
        const val DOCTOR="vedamrit_doctor_jwt"
        private const val BOX="sealed_credentials_v1"
        private const val EPOCH="medical_document_session_epoch"
        private const val MAX_PENDING=32
        private const val RESET_WARNING="credential_reset_warning_until"
        private val Lock=Any()
        fun forDoctor(context:Context)=AuthTokenStore(context.applicationContext,DOCTOR)
        internal fun forNamespace(context:Context,name:String)=AuthTokenStore(context.applicationContext,name)
    }
}
