package com.example.vedaahar.auth

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.dp
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import kotlinx.coroutines.launch
import java.io.IOException

/** Plain-language sign-out acknowledgement, including durable offline retries. */
@Composable
fun PendingSignOutNotice() {
    val context=LocalContext.current.applicationContext
    var pending by remember { mutableIntStateOf(SessionRevocations.pending(context)) }
    fun storageReset()=AuthTokenStore(context).hasUnconfirmedStorageReset()||AuthTokenStore.forDoctor(context).hasUnconfirmedStorageReset()
    var reset by remember { mutableStateOf(storageReset()) }
    val scope=rememberCoroutineScope()
    var retrying by remember { mutableStateOf(false) }
    DisposableEffect(context) {
        val update={pending=SessionRevocations.pending(context);reset=storageReset()}
        val patient=AuthTokenStore(context).observeChanges(update)
        val doctor=AuthTokenStore.forDoctor(context).observeChanges(update)
        onDispose {patient();doctor()}
    }
    if(pending>0||reset) Surface(color=MaterialTheme.colorScheme.secondaryContainer) {
        Column(Modifier.fillMaxWidth().padding(12.dp).testTag("signout-pending")) {
            if(reset) Text("Credential storage was reset. Older server sessions may still be active. Sign in to each affected account and use Account security to sign out all devices.")
            if(pending>0) Text("Signed out on this phone. Server sign-out is pending until a connection is available.")
            if(pending>0) TextButton(enabled=!retrying,onClick={scope.launch {
                retrying=true
                try {SessionRevocations.flush(context)} finally {retrying=false;pending=SessionRevocations.pending(context)}
            }}) {Text(if(retrying) "Retrying…" else "Retry server sign-out")}
        }
    }
}

/** Reuses the role's Retrofit/JWT stack; passwords are never saved in UI state. */
@Composable
fun SessionSecurityControls(doctor:Boolean=false,onSignedOut:()->Unit) {
    val context=LocalContext.current.applicationContext
    val store=remember(context,doctor) {if(doctor) AuthTokenStore.forDoctor(context) else AuthTokenStore(context)}
    var expanded by remember { mutableStateOf(false) }
    var current by remember { mutableStateOf("") }
    var replacement by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope=rememberCoroutineScope()
    fun submit(changePassword:Boolean) {
        val captured=store.snapshot()
        val owner=PatientSession.keyFor(captured.access,BuildConfig.AGENTIC_API_BASE_URL) ?: return
        val payload=PasswordChangeRequest(current,replacement)
        current="";replacement="";busy=true;message=null
        scope.launch {
            try {
                val api=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,store,SessionSecurityApi::class.java,owner) {
                    store.snapshot().epoch==captured.epoch
                }
                val response=if(changePassword) api.changePassword(payload) else api.logoutAll()
                response.errorBody()?.close()
                if(store.snapshot().epoch!=captured.epoch) return@launch
                if(response.code()==204 || response.code()==401) {
                    val other=if(doctor) AuthTokenStore(context) else AuthTokenStore.forDoctor(context)
                    val otherSnapshot=other.snapshot()
                    if(PatientSession.keyFor(otherSnapshot.access,BuildConfig.AGENTIC_API_BASE_URL)==owner) other.clearIfCurrent(otherSnapshot)
                    store.clear();onSignedOut()
                } else message=if(response.code()==400) "Check your current password and use a strong new password of at least eight characters."
                    else "The server could not confirm the change. Retry when connected."
            } catch (_:IOException) {message="No server confirmation. Your session is retained; reconnect and retry."}
            catch (_:RuntimeException) {message="Session security is unavailable. Please retry."}
            finally {busy=false}
        }
    }
    Column(Modifier.fillMaxWidth(),verticalArrangement=Arrangement.spacedBy(8.dp)) {
        TextButton(onClick={expanded=!expanded},modifier=Modifier.testTag("session-security")) {Text("Account security")}
        if(expanded) {
            Text("Changing your password signs out every device, including this phone.")
            OutlinedTextField(current,{current=it},label={Text("Current password")},singleLine=true,
                keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password,autoCorrectEnabled=false),
                visualTransformation=PasswordVisualTransformation(),enabled=!busy,modifier=Modifier.testTag("current-password"))
            OutlinedTextField(replacement,{replacement=it},label={Text("New password")},singleLine=true,
                keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Password,autoCorrectEnabled=false),
                visualTransformation=PasswordVisualTransformation(),enabled=!busy,modifier=Modifier.testTag("new-password"))
            Button(onClick={submit(true)},enabled=!busy&&current.isNotBlank()&&replacement.isNotBlank(),modifier=Modifier.testTag("change-password")) {Text("Change password and sign out")}
            OutlinedButton(onClick={submit(false)},enabled=!busy,modifier=Modifier.testTag("logout-all")) {Text("Sign out all devices")}
            message?.let {Text(it,modifier=Modifier.testTag("session-security-error"))}
        }
    }
}
