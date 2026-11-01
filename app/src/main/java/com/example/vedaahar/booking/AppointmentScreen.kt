package com.example.vedaahar.booking

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.*
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.example.vedaahar.BackButton
import com.example.vedaahar.network.dto.AppointmentDto
import com.example.vedaahar.network.dto.BookingSlotDto
import com.example.vedaahar.network.dto.CareDoctorDto
import com.example.vedaahar.ui.theme.ForestGreen

const val BookingUnavailableText = "Booking is unavailable. No eligible consultation slots are available."

@Composable
fun DoctorBookingEntry(doctor: CareDoctorDto, model: BookingViewModel, onSignIn: () -> Unit) {
    val state by model.state.collectAsState()
    Column(Modifier.fillMaxWidth().testTag("doctor-booking-entry"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Appointments", style = MaterialTheme.typography.titleMedium, modifier = Modifier.semantics { heading() })
        when {
            state.slotsLoading -> Text("Checking appointment availability…", Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            state.slotsError != null -> BookingErrorPanel(state.slotsError!!, { model.loadSlots() }, onSignIn)
            state.pending -> {
                Text("A previous appointment request needs checking.")
                OutlinedButton(onClick = model::recover) { Text("Resolve previous request") }
            }
            state.doctor?.id == doctor.id && state.slots.any { it.validFuture(System.currentTimeMillis()) } -> {
                if (state.sessionReady) Button(onClick = model::openSlots) { Text("Book Appointment") }
                else OutlinedButton(onClick = onSignIn) { Text("Sign in to book") }
            }
            else -> Text(BookingUnavailableText)
        }
    }
}

@Composable
fun AppointmentScreen(model: BookingViewModel, onSignIn: () -> Unit, onBrowseDoctors: () -> Unit) {
    val state by model.state.collectAsState()
    var cancelPrompt by rememberSaveable { mutableStateOf(false) }
    val scrollState = key(state.page) { rememberLazyListState() }
    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner, model) {
        var stopped = false
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) stopped = true
            if (event == Lifecycle.Event.ON_RESUME && stopped) { stopped = false; model.resume() }
        }
        owner.lifecycle.addObserver(observer)
        onDispose { owner.lifecycle.removeObserver(observer) }
    }
    BackHandler { model.back() }
    Surface(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().testTag("appointments-screen"),
            state = scrollState,
            contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item { BackButton(onClick = model::back, text = when (state.page) {
                BookingPage.REVIEW -> "Available times"
                BookingPage.DETAIL, BookingPage.RESULT -> "My Appointments"
                else -> "Community Care"
            }) }
            item { Text(when (state.page) {
                BookingPage.HOME -> "Appointment booking"
                BookingPage.SLOTS -> "Available consultation times"
                BookingPage.REVIEW -> "Review appointment"
                BookingPage.RESULT -> if (state.detail?.status == "REQUESTED") "Appointment requested" else "Appointment status"
                BookingPage.MINE -> "My Appointments"
                BookingPage.DETAIL -> "Appointment details"
                BookingPage.RECOVER -> "Check previous request"
                else -> "Appointments"
            }, style = MaterialTheme.typography.headlineMedium, color = ForestGreen, modifier = Modifier.fillMaxWidth().semantics { heading() }) }
            state.notice?.let { notice -> item { Text(notice, Modifier.semantics { liveRegion = LiveRegionMode.Polite }) } }
            if (state.submitting || state.privateLoading) item { LoadingBooking(if (state.submitting)
                if (state.page == BookingPage.DETAIL) "Cancelling appointment…" else "Sending appointment request…" else "Loading appointments…") }
            state.error?.let { error -> item { BookingErrorPanel(error, model::retry, onSignIn) } }

            when (state.page) {
                BookingPage.HOME -> {
                    item { Text("Choose a verified doctor and hospital with available consultation times. No payments are collected.") }
                    if (state.slotsLoading) item { LoadingBooking("Checking appointment availability…") }
                    state.slotsError?.let { item { BookingErrorPanel(it, { model.loadSlots() }, onSignIn) } }
                    if (!state.slotsLoading && state.slotsError == null) item {
                        Text(if (state.slots.isEmpty()) BookingUnavailableText else "Choose a doctor from the verified directory to view their available times.")
                    }
                    item { OutlinedButton(onClick = onBrowseDoctors) { Text("Browse verified doctors") } }
                    item { Button(onClick = { model.openMine() }) { Text("My Appointments") } }
                }
                BookingPage.SLOTS -> {
                    item { Text(state.doctor?.name.orEmpty(), style = MaterialTheme.typography.titleMedium) }
                    item {
                        Text("Hospital", style = MaterialTheme.typography.labelLarge)
                        LazyRow(Modifier.testTag("booking-hospitals"), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            item { FilterChip(selected = state.hospitalId == null, onClick = { model.hospital(null) }, label = { Text("All eligible hospitals") }) }
                            items(state.doctor?.hospitals.orEmpty().toList(), key = { it.first }) { (id, name) ->
                                FilterChip(selected = state.hospitalId == id, onClick = { model.hospital(id) }, label = { Text(name) }, modifier = Modifier.testTag("booking-hospital-$id"))
                            }
                        }
                    }
                    if (state.slotsLoading) item { LoadingBooking("Loading available times…") }
                    state.slotsError?.let { item { BookingErrorPanel(it, { model.loadSlots() }, onSignIn) } }
                    if (!state.slotsLoading && state.slotsError == null && state.slots.isEmpty()) item { Text(BookingUnavailableText) }
                    val dates = state.slots.distinctBy { BookingTime.dateKey(it.startsAt, it.timeZone) }
                    if (dates.isNotEmpty()) item {
                        Text("Consultation date", style = MaterialTheme.typography.labelLarge)
                        LazyRow(Modifier.testTag("booking-dates"), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            item { FilterChip(selected = state.date == null, onClick = { model.date(null) }, label = { Text("All dates") }) }
                            items(dates, key = { BookingTime.dateKey(it.startsAt, it.timeZone) }) { slot ->
                                val date = BookingTime.dateKey(slot.startsAt, slot.timeZone)
                                FilterChip(selected = state.date == date, onClick = { model.date(date) }, label = { Text(BookingTime.date(slot.startsAt, slot.timeZone)) }, modifier = Modifier.testTag("booking-date-$date"))
                            }
                        }
                    }
                    items(state.slots.filter { state.date == null || BookingTime.dateKey(it.startsAt, it.timeZone) == state.date }, key = { it.id }) { slot ->
                        Card(onClick = { model.selectSlot(slot.id) }, modifier = Modifier.fillMaxWidth().testTag("booking-slot-${slot.id}").semantics { selected = state.selectedSlot?.id == slot.id }) {
                            Row(Modifier.padding(12.dp)) {
                                RadioButton(selected = state.selectedSlot?.id == slot.id, onClick = { model.selectSlot(slot.id) })
                                Column { SlotInformation(slot) }
                            }
                        }
                    }
                    if (state.moreSlots && !state.slotsLoading) item { OutlinedButton(onClick = model::loadMoreSlots) { Text("More available times") } }
                    if (state.slots.isNotEmpty()) item {
                        Button(enabled = state.sessionReady && state.selectedSlot?.validFuture(System.currentTimeMillis()) == true, onClick = model::review) { Text("Review appointment") }
                        if (!state.sessionReady) OutlinedButton(onClick = onSignIn) { Text("Sign in to book") }
                    }
                    item { OutlinedButton(onClick = { model.loadSlots() }, enabled = !state.slotsLoading) { Text("Refresh available times") } }
                }
                BookingPage.REVIEW -> state.selectedSlot?.let { slot ->
                    item { Text(slot.doctorName.orEmpty(), style = MaterialTheme.typography.titleLarge); SlotInformation(slot) }
                    item { Text("This submits an appointment request. The hospital must confirm it. You can cancel before the scheduled start. No payment is collected.") }
                    item { Button(onClick = model::confirm, enabled = !state.submitting && state.sessionReady) { Text("Confirm appointment request") } }
                }
                BookingPage.RESULT, BookingPage.DETAIL -> state.detail?.let { appointment ->
                    item { AppointmentInformation(appointment) }
                    if (state.page == BookingPage.RESULT) {
                        if (appointment.status == "REQUESTED") item { Text("Your request is awaiting hospital confirmation.") }
                        item { OutlinedButton(onClick = { model.openDetail(appointment.id) }) { Text("View appointment details") } }
                    } else if (appointment.canCancel(System.currentTimeMillis())) item {
                        OutlinedButton(onClick = {
                            if (appointment.canCancel(System.currentTimeMillis())) cancelPrompt = true
                            else model.openDetail(appointment.id, "The cancellation deadline has passed. Review the latest details.")
                        }, enabled = !state.submitting) { Text("Cancel appointment") }
                    }
                    item { OutlinedButton(onClick = { model.openMine() }, enabled = !state.submitting) { Text("View My Appointments") } }
                }
                BookingPage.MINE -> {
                    if (!state.privateLoading && state.error == null && state.appointments.isEmpty()) item { Text("You have no appointments.") }
                    for ((section, records) in listOf("Upcoming" to state.appointments.filter { it.upcoming(System.currentTimeMillis()) },
                        "Past and closed" to state.appointments.filterNot { it.upcoming(System.currentTimeMillis()) })) {
                        if (records.isNotEmpty()) item { Text(section, style = MaterialTheme.typography.titleLarge, modifier = Modifier.semantics { heading() }) }
                        items(records, key = { it.id }) { record ->
                            Card(onClick = { model.openDetail(record.id) }, modifier = Modifier.fillMaxWidth().testTag("appointment-${record.id}")) {
                                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) { AppointmentInformation(record) }
                            }
                        }
                    }
                    if (state.moreAppointments && !state.privateLoading) item { OutlinedButton(onClick = { model.openMine(true) }) { Text("More appointments") } }
                    item { OutlinedButton(onClick = { model.openMine() }, enabled = !state.privateLoading) { Text("Refresh appointments") } }
                }
                BookingPage.RECOVER -> {
                    item { Text("The previous request may have reached the hospital. Retry the same request to check its outcome; this uses the original request key and does not create a duplicate.") }
                    item { Button(onClick = model::confirm, enabled = !state.submitting && state.sessionReady) { Text("Retry same request") } }
                    item { OutlinedButton(onClick = { model.openMine() }, enabled = !state.submitting) { Text("Check My Appointments") } }
                }
                else -> Unit
            }
            if (state.pending && state.page != BookingPage.RECOVER && !state.submitting) item {
                OutlinedButton(onClick = model::recover) { Text("Resolve previous request") }
            }
            item { Spacer(Modifier.height(90.dp)) }
        }
    }
    if (cancelPrompt && state.page == BookingPage.DETAIL && state.detail?.canCancel(System.currentTimeMillis()) == true) {
        AlertDialog(onDismissRequest = { cancelPrompt = false }, title = { Text("Cancel this appointment?") },
            text = { Text("The hospital will release this consultation time. This action cannot be undone.") },
            confirmButton = { TextButton(onClick = { cancelPrompt = false; model.cancel() }) { Text("Yes, cancel appointment") } },
            dismissButton = { TextButton(onClick = { cancelPrompt = false }) { Text("Keep appointment") } })
    }
}

@Composable
private fun SlotInformation(slot: BookingSlotDto) {
    Text(slot.hospitalName.orEmpty(), style = MaterialTheme.typography.titleMedium)
    Text(BookingTime.date(slot.startsAt, slot.timeZone))
    Text("${BookingTime.time(slot.startsAt, slot.timeZone)} – ${BookingTime.time(slot.endsAt, slot.timeZone)}")
    Text(slot.timeZone.orEmpty(), style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun AppointmentInformation(record: AppointmentDto) {
    Text(record.doctorName.orEmpty(), style = MaterialTheme.typography.titleMedium, color = ForestGreen)
    Text(record.hospitalName.orEmpty())
    Text(BookingTime.date(record.startsAt, record.timeZone))
    Text("${BookingTime.time(record.startsAt, record.timeZone)} – ${BookingTime.time(record.endsAt, record.timeZone)} (${record.timeZone.orEmpty()})")
    Text(appointmentStatus(record.status), style = MaterialTheme.typography.labelLarge)
}

@Composable
private fun LoadingBooking(text: String) {
    LinearProgressIndicator(Modifier.fillMaxWidth())
    Text(text, Modifier.semantics { liveRegion = LiveRegionMode.Polite })
}

@Composable
private fun BookingErrorPanel(error: BookingError, retry: () -> Unit, onSignIn: () -> Unit) {
    Text(bookingErrorMessage(error), color = MaterialTheme.colorScheme.error, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
    if (error == BookingError.AUTH) OutlinedButton(onClick = onSignIn) { Text("Sign in again") }
    else if (error != BookingError.FORBIDDEN) OutlinedButton(onClick = retry) { Text("Retry appointments") }
}
