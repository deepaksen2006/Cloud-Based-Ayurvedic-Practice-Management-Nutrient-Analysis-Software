package com.example.vedaahar.doctor.ui

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.vedaahar.doctor.data.*
import com.example.vedaahar.doctor.viewmodel.DoctorViewModel
import com.example.vedaahar.doctor.viewmodel.DoctorUiState
import com.example.vedaahar.network.dto.WellnessPlanResponse
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun DoctorModuleRoute(onBack: () -> Unit, modifier: Modifier = Modifier) {
    val context=LocalContext.current.applicationContext
    val repository=remember(context) { DoctorRepository.create(context) }
    val model:DoctorViewModel=viewModel(factory=remember(repository) { DoctorViewModel.Factory(repository) })
    val lifecycle=LocalLifecycleOwner.current
    DisposableEffect(model,lifecycle) {
        val observer=LifecycleEventObserver { _,event -> when(event) {
            Lifecycle.Event.ON_RESUME -> model.refresh()
            Lifecycle.Event.ON_STOP -> model.background()
            else -> Unit
        } }
        lifecycle.lifecycle.addObserver(observer)
        val stop=DoctorRepository.tokens(context).observeChanges { model.sessionChanged() }
        onDispose { lifecycle.lifecycle.removeObserver(observer); stop(); model.background() }
    }
    LaunchedEffect(model) { model.refresh() }
    val leave={ model.logout(); onBack() }
    BackHandler { leave() }
    DoctorWorkspace(model,leave,modifier)
}

/** Shared by normal navigation and the opt-in physical workflow acceptance. */
@Composable
fun DoctorWorkspace(model: DoctorViewModel, onBack: () -> Unit, modifier: Modifier = Modifier) {
    val state by model.uiState.collectAsState()
    val context=LocalContext.current
    val scope=rememberCoroutineScope()
    var pickerSession by remember { mutableStateOf<String?>(null) }
    var pickerRevision by remember { mutableStateOf<Int?>(null) }
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        val expected=pickerSession
        val revision=pickerRevision
        if (uri!=null && expected!=null) scope.launch {
            val content=runCatching { withContext(Dispatchers.IO) {
                val mime=context.contentResolver.getType(uri) ?: "application/octet-stream"
                val bytes=context.contentResolver.openInputStream(uri)?.use { it.readBytesBounded(DoctorRepository.MAX_CREDENTIAL_BYTES) }
                    ?: throw java.io.IOException("No credential data")
                bytes to mime
            } }
            content.onSuccess { model.uploadCredential(it.first,it.second,expected,revision) }
                .onFailure { model.showInputError("Credential could not be read. Choose a PDF, PNG or JPEG of at most 5 MiB.") }
        }
    }
    Surface(modifier.fillMaxSize(), color=MaterialTheme.colorScheme.background) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement=Arrangement.spacedBy(14.dp)) {
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                TextButton(onClick=onBack) { Text("Back to patient welcome") }
                if (state.session!=null) TextButton(onClick=model::logout,modifier=Modifier.testTag("doctor-logout")) { Text("Sign out") }
            }
            Text("Doctor workspace",style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.Bold)
            if (state.loading || state.busy) LinearProgressIndicator(Modifier.fillMaxWidth().testTag("doctor-loading"))
            state.error?.let { Text(it.message,color=MaterialTheme.colorScheme.error,modifier=Modifier.testTag("doctor-error")) }
            state.notice?.let { Text(it,modifier=Modifier.testTag("doctor-notice")) }
            if (state.session==null) DoctorAuthForm(state,model)
            else {
                com.example.vedaahar.auth.SessionSecurityControls(doctor=true,onSignedOut=model::logout)
                Button(onClick={model.refresh()},enabled=!state.busy,modifier=Modifier.testTag("doctor-refresh")) { Text("Refresh verification and reports") }
                state.profile?.let { doctor ->
                    DoctorProfilePanel(doctor,state.loading||state.busy,model) {
                        pickerSession=state.session
                        pickerRevision=doctor.revision
                        picker.launch(arrayOf("application/pdf","image/png","image/jpeg"))
                    }
                    if (doctor.canReview && !state.loading) {
                        if (state.selected!=null) DoctorReportPanel(state.selected!!,state,model)
                        else DoctorQueue(state,model)
                    } else if (!doctor.canReview) Text(verificationMessage(doctor.verificationStatus),modifier=Modifier.testTag("doctor-access-restricted"))
                }
            }
        }
    }
}

fun verificationMessage(status:String)=when(status) {
    "DRAFT" -> "Complete your council, jurisdiction and qualifications, upload supporting evidence if available, then submit for independent verification."
    "PENDING" -> "Your credentials are pending independent review. Assigned patient information is restricted until verification is complete."
    "REJECTED" -> "Credential verification was rejected. Read the review reason, correct your profile or evidence, and resubmit."
    "SUSPENDED" -> "Doctor access is suspended. Contact the verification team. Editing your profile cannot lift a suspension."
    "VERIFIED" -> "Your account is inactive or report access is unavailable. Refresh or contact the verification team."
    else -> "Verification status is unavailable. Refresh before continuing."
}

@Composable
private fun DoctorAuthForm(state:DoctorUiState,model:DoctorViewModel) {
    var register by remember { mutableStateOf(false) }
    var identifier by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    LaunchedEffect(state.notice) { if(state.notice?.startsWith("Continue to sign in")==true) { register=false;password="" } }
    Row {
        TextButton(onClick={register=false},enabled=!state.loading) { Text("Doctor sign in") }
        TextButton(onClick={register=true},enabled=!state.loading,modifier=Modifier.testTag("doctor-show-register")) { Text("Register doctor") }
    }
    if(register) DoctorProfileForm(null,state.loading) { registration -> model.register(registration) }
    else {
        Input("Email or phone",identifier,{identifier=it},"doctor-identifier",!state.loading)
        OutlinedTextField(password,{password=it},label={Text("Password")},visualTransformation=PasswordVisualTransformation(),
            modifier=Modifier.fillMaxWidth().testTag("doctor-password"),enabled=!state.loading,singleLine=true)
        Button(onClick={model.login(identifier,password);password=""},enabled=!state.loading&&identifier.isNotBlank()&&password.isNotBlank(),
            modifier=Modifier.fillMaxWidth().testTag("doctor-login")) { Text("Sign in as doctor") }
    }
}

@Composable
private fun DoctorProfilePanel(doctor:DoctorProfile,busy:Boolean,model:DoctorViewModel,onUpload:()->Unit) {
    Text(doctor.fullName,style=MaterialTheme.typography.titleLarge)
    Text("Verification: ${doctor.verificationStatus}",modifier=Modifier.testTag("doctor-verification-${doctor.verificationStatus}"))
    Text("${doctor.registrationNumber} · ${doctor.council}\n${doctor.jurisdiction}")
    Text("${doctor.specialization} · ${doctor.clinicName}")
    Text(if(doctor.credentialAvailable) "Credential uploaded privately. Uploading evidence does not grant verification." else "No current private credential uploaded. Trusted council evidence can also be reviewed by the verification team.")
    Text("Registration format checks do not establish professional standing. An independent authorized verifier must review trusted evidence.")
    doctor.affiliations.orEmpty().forEach { Text("${it.hospitalName}: ${if(it.active&&it.verified) "Verified hospital affiliation" else "Not a verified active hospital affiliation"}") }
    Expandable("Profile and credentials",key=doctor.id.toString()) {
        DoctorProfileForm(doctor,busy) { form ->
            model.updateProfile(mapOf("full_name" to form.fullName,"phone" to form.phone,
                "bams_registration_number" to form.registrationNumber,"registration_council" to form.council,
                "registration_jurisdiction" to form.jurisdiction,"qualifications" to form.qualifications,
                "specialization" to form.specialization,"experience" to form.experience,"clinic_name" to form.clinicName,
                "consultation_fee" to form.consultationFee,"bio" to form.bio,"expected_revision" to doctor.revision))
        }
        OutlinedButton(onClick=onUpload,enabled=!busy,modifier=Modifier.testTag("doctor-upload-credential")) { Text("Upload private credential") }
    }
    if (doctor.verificationStatus in setOf("DRAFT","REJECTED"))
        Button(onClick=model::submitCredentials,enabled=!busy,modifier=Modifier.testTag("doctor-submit-credentials")) { Text("Submit credentials for verification") }
    Expandable("Verification history",key=doctor.id.toString()) {
        if(doctor.verificationHistory.isNullOrEmpty()) Text("No verification decisions yet.")
        doctor.verificationHistory.orEmpty().forEach { event ->
            Text("${event.action} · ${event.status} · ${event.timestamp.orEmpty()}",fontWeight=FontWeight.Bold)
            event.reason?.takeIf(String::isNotBlank)?.let { Text(it) }
        }
    }
}

@Composable
private fun DoctorProfileForm(profile:DoctorProfile?,busy:Boolean,onSave:(DoctorRegistration)->Unit) {
    val key="${profile?.id}:${profile?.revision}"
    var name by remember(key) { mutableStateOf(profile?.fullName.orEmpty()) }
    var phone by remember(key) { mutableStateOf(profile?.phone.orEmpty()) }
    var email by remember(key) { mutableStateOf(profile?.email.orEmpty()) }
    var password by remember(key) { mutableStateOf("") }
    var registration by remember(key) { mutableStateOf(profile?.registrationNumber.orEmpty()) }
    var council by remember(key) { mutableStateOf(profile?.council.orEmpty()) }
    var jurisdiction by remember(key) { mutableStateOf(profile?.jurisdiction.orEmpty()) }
    var qualifications by remember(key) { mutableStateOf(profile?.qualifications.orEmpty().joinToString(", ")) }
    var specialization by remember(key) { mutableStateOf(profile?.specialization.orEmpty()) }
    var experience by remember(key) { mutableStateOf(profile?.experience?.toString().orEmpty()) }
    var clinic by remember(key) { mutableStateOf(profile?.clinicName.orEmpty()) }
    var fee by remember(key) { mutableStateOf(profile?.consultationFee.orEmpty()) }
    var bio by remember(key) { mutableStateOf(profile?.bio.orEmpty()) }
    Input("Full name",name,{name=it},"doctor-name",!busy)
    Input("Phone",phone,{phone=it},"doctor-phone",!busy)
    Input("Email",email,{email=it},"doctor-email",!busy&&profile==null)
    if(profile==null) OutlinedTextField(password,{password=it},label={Text("Password")},visualTransformation=PasswordVisualTransformation(),
        modifier=Modifier.fillMaxWidth().testTag("doctor-register-password"),singleLine=true,enabled=!busy)
    Input("Medical registration number",registration,{registration=it},"doctor-registration",!busy)
    Input("Issuing medical council",council,{council=it},"doctor-council",!busy)
    Input("Registration country / state / jurisdiction",jurisdiction,{jurisdiction=it},"doctor-jurisdiction",!busy)
    Input("Qualifications (comma separated)",qualifications,{qualifications=it},"doctor-qualifications",!busy)
    Input("Specialization",specialization,{specialization=it},"doctor-specialization",!busy)
    Input("Years of experience",experience,{experience=it},"doctor-experience",!busy)
    Input("Clinic name",clinic,{clinic=it},"doctor-clinic",!busy)
    Input("Consultation fee",fee,{fee=it},"doctor-fee",!busy)
    Input("Professional biography",bio,{bio=it},"doctor-bio",!busy)
    val valid=listOf(name,phone,email,registration,council,jurisdiction,qualifications,specialization,clinic).all(String::isNotBlank)&&
        experience.toIntOrNull() in 0..70 && (fee.toBigDecimalOrNull()?.signum()?:-1)>=0 && (profile!=null||password.length>=8)
    Button(onClick={
        onSave(DoctorRegistration(name.trim(),phone.trim(),email.trim(),password,registration.trim(),council.trim(),jurisdiction.trim(),
            qualifications.split(',').map(String::trim).filter(String::isNotBlank),specialization.trim(),experience.toInt(),clinic.trim(),fee,bio))
        password=""
    },enabled=!busy&&valid,modifier=Modifier.fillMaxWidth().testTag(if(profile==null) "doctor-register" else "doctor-save-profile")) {
        Text(if(profile==null) "Create doctor account" else "Save profile")
    }
    if(profile!=null) Text("Changing identity or professional claims requires re-verification and can invalidate previous report approval.")
}

@Composable
private fun DoctorQueue(state:DoctorUiState,model:DoctorViewModel) {
    Text("Assigned reports",style=MaterialTheme.typography.titleLarge)
    for ((status,label) in listOf("PENDING" to "Pending reviews","APPROVED" to "Approved reports","REJECTED" to "Rejected reports",
        "CHANGES_REQUESTED" to "Revision requests","ALL" to "All report history"))
        FilterChip(selected=state.filter==status,onClick={model.refresh(status)},label={Text(label)},modifier=Modifier.testTag("doctor-filter-$status"))
    if(state.reports.isEmpty()) Text("No assigned reports in this category.",modifier=Modifier.testTag("doctor-empty"))
    state.reports.forEach { report ->
        OutlinedCard(onClick={model.openReport(report.id)},modifier=Modifier.fillMaxWidth().testTag("doctor-report-${report.id}")) {
            Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                Text(report.patientLabel ?: "Assigned patient",fontWeight=FontWeight.Bold)
                Text("Report #${report.id} · version ${report.version} · ${report.status.orEmpty()}")
                if(!report.inputsCurrent || !report.latestVersion) Text("Outdated inputs or historical version; review freshness before taking action.")
            }
        }
    }
    Row {
        if(state.page>1) TextButton(onClick={model.refresh(state.filter,state.page-1)}) { Text("Previous page") }
        if(state.hasNext) TextButton(onClick={model.refresh(state.filter,state.page+1)}) { Text("Next page") }
    }
}

@Composable
private fun DoctorReportPanel(plan:WellnessPlanResponse,state:DoctorUiState,model:DoctorViewModel) {
    val key="${state.session}:${plan.id}:${plan.contentFingerprint}"
    var feedback by remember(key) { mutableStateOf("") }
    var comments by remember(key) { mutableStateOf("") }
    var instructions by remember(key) { mutableStateOf("") }
    var acknowledged by remember(key) { mutableStateOf(false) }
    var confirmation by remember(key) { mutableStateOf<ReviewAction?>(null) }
    TextButton(onClick={model.refresh()},enabled=!state.busy) { Text("Back to assigned reports") }
    Text(plan.patientLabel ?: "Assigned patient",style=MaterialTheme.typography.titleLarge)
    Text("Report #${plan.id} · version ${plan.version}",modifier=Modifier.testTag("doctor-selected-version"))
    Text("Review status: ${plan.doctorStatus}",modifier=Modifier.testTag("doctor-report-status"))
    Text("Technical validation: ${plan.validationStatus}")
    if(!plan.inputsCurrent) Text("Patient assessment or profile changed. Generate a current report before approval.",color=MaterialTheme.colorScheme.error)
    plan.reviewChecks?.failures.orEmpty().forEach { Text(it,color=MaterialTheme.colorScheme.error) }
    plan.reviewChecks?.warnings.orEmpty().forEach { Text(it) }
    Expandable("Saved patient assessment",key=key) { ReportFacts(plan.assessmentSummary) }
    Expandable("Diet plan and patient safety information",key=key) { ReportFacts(plan.dietPlan) }
    Expandable("Lifestyle plan and source evidence",key=key) { ReportFacts(plan.lifestylePlan) }
    Input("Feedback / reason for rejection or revision",feedback,{feedback=it},"doctor-review-feedback",!state.busy)
    Input("Review comments",comments,{comments=it},"doctor-review-comments",!state.busy)
    Input("Revised doctor instructions (optional; one per line)",instructions,{instructions=it},"doctor-revised-instructions",!state.busy)
    Text("A revision without changed instructions stays pending content correction. New instructions create a separately validated version; approval is a separate review.")
    if(instructions.isNotBlank()) Text("Save these instructions with Request revision before approving the resulting version.")
    Row {
        Checkbox(acknowledged,{acknowledged=it},enabled=!state.busy,modifier=Modifier.testTag("doctor-acknowledge-warnings"))
        Text("I reviewed the saved report, patient safety information, source limitations and listed warnings.",Modifier.weight(1f))
    }
    val controls=plan.reviewCapabilities
    Button(onClick={confirmation=ReviewAction.APPROVE},enabled=!state.busy&&controls?.canApprove==true&&acknowledged&&instructions.isBlank(),
        modifier=Modifier.fillMaxWidth().testTag("doctor-approve")) { Text("Approve this version") }
    OutlinedButton(onClick={confirmation=ReviewAction.REJECT},enabled=!state.busy&&controls?.canReject==true&&feedback.isNotBlank(),
        modifier=Modifier.fillMaxWidth().testTag("doctor-reject")) { Text("Reject this version") }
    OutlinedButton(onClick={confirmation=ReviewAction.REVISE},enabled=!state.busy&&controls?.canRequestRevision==true&&feedback.isNotBlank(),
        modifier=Modifier.fillMaxWidth().testTag("doctor-request-revision")) { Text("Request revision") }
    Text("Review and version history",style=MaterialTheme.typography.titleMedium)
    state.history.forEach { version ->
        TextButton(onClick={model.openReport(version.id)},enabled=!state.busy) { Text("Version ${version.version} · ${version.doctorStatus}") }
        version.reviewHistory.orEmpty().forEach { event ->
            Text("${event.decision} · ${event.doctorName.orEmpty()} · ${event.reviewedAt.orEmpty()}",fontWeight=FontWeight.Bold)
            if(!event.feedback.isNullOrBlank()) Text(event.feedback)
            if(!event.comments.isNullOrBlank()) Text(event.comments)
        }
    }
    Row {
        if(state.historyPage>1) TextButton(onClick={model.loadHistory(state.historyPage-1)}) { Text("Previous history") }
        if(state.historyHasNext) TextButton(onClick={model.loadHistory(state.historyPage+1)}) { Text("More history") }
    }
    confirmation?.let { action -> AlertDialog(onDismissRequest={confirmation=null},title={Text("Confirm ${action.name.lowercase()} for version ${plan.version}")},
        text={Text("${plan.patientLabel ?: "Assigned patient"} · report #${plan.id}. The server will check your authorization and the exact reviewed content again.")},
        confirmButton={TextButton(onClick={confirmation=null;model.decide(action,feedback,comments,acknowledged,instructions)},modifier=Modifier.testTag("doctor-confirm-decision")) { Text("Confirm decision") }},
        dismissButton={TextButton(onClick={confirmation=null}) { Text("Cancel") }}) }
}

@Composable
private fun Input(label:String,value:String,onChange:(String)->Unit,tag:String,enabled:Boolean) {
    OutlinedTextField(value,onChange,label={Text(label)},enabled=enabled,modifier=Modifier.fillMaxWidth().testTag(tag))
}

@Composable
private fun Expandable(title:String,key:String,content:@Composable ()->Unit) {
    var expanded by remember(title,key) { mutableStateOf(false) }
    OutlinedCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
            TextButton(onClick={expanded=!expanded}) { Text("${if(expanded) "Hide" else "Show"} $title") }
            if(expanded) content()
        }
    }
}

@Composable
private fun ReportFacts(value:Any?) {
    when(value) {
        is Map<*,*> -> value.forEach { (name,item) ->
            Column(Modifier.fillMaxWidth().padding(start=8.dp,bottom=8.dp)) {
                Text(name.toString().replace('_',' ').replaceFirstChar(Char::uppercase),fontWeight=FontWeight.SemiBold)
                ReportFacts(item)
            }
        }
        is List<*> -> if(value.isEmpty()) Text("None recorded") else value.forEach { ReportFacts(it) }
        null -> Text("Not provided")
        else -> Text(value.toString())
    }
}
