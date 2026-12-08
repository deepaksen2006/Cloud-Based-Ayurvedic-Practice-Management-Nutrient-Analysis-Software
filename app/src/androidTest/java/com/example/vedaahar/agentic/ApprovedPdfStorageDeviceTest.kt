package com.example.vedaahar.agentic

import android.content.*
import android.content.pm.PackageManager
import android.graphics.pdf.PdfRenderer
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.network.dto.WellnessPlanResponse
import com.google.gson.Gson
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.File
import java.io.FileNotFoundException
import java.util.UUID

@RunWith(AndroidJUnit4::class)
class ApprovedPdfStorageDeviceTest {
    private val real=InstrumentationRegistry.getInstrumentation().targetContext
    private val namespace="approved_pdf_test_${UUID.randomUUID()}"
    private val ownerA="$namespace|1"
    private val ownerB="$namespace|2"
    private var current:String?=ownerA
    private var inputsCurrent=true
    private val preferences=mutableSetOf<String>()
    private val uris=mutableListOf<android.net.Uri>()
    private val root=File(real.noBackupFilesDir,namespace)
    private val context=object:ContextWrapper(real) {
        override fun getApplicationContext():Context=this
        override fun getNoBackupFilesDir()=root
        override fun getSharedPreferences(name:String,mode:Int):SharedPreferences {
            preferences+=namespace+name;return real.getSharedPreferences(namespace+name,mode)
        }
        override fun startActivity(intent:Intent) {} // URI/permission tests; live viewer tested separately.
    }
    private fun store(owner:String=ownerA)=PatientPdfStore(context,owner,{current},{inputsCurrent},approvedReports=true)
    private fun public()=PublicPdfDownloads(context,ownerA,approvedReports=true) {current}
    private fun plan()=Gson().fromJson("""{"id":${9000000000L+(System.nanoTime() and 0xffffff)},"version":3,"assessment_id":7,"assessment_version":"${"a".repeat(64)}","profile_version":"${"b".repeat(64)}","content_fingerprint":"${"c".repeat(64)}","inputs_current":true,"approval_current":true,"approved_pdf_available":true,"doctor_status":"APPROVED"}""",WellnessPlanResponse::class.java)
    @After fun cleanup() {
        uris.forEach { real.contentResolver.delete(it,null,null) }
        preferences.forEach { real.deleteSharedPreferences(it) }
        root.deleteRecursively()
        listOf(ownerA,ownerB).forEach { File(real.cacheDir,"patient_approved_reports/${reportOwnerHash(it)}").deleteRecursively() }
    }

    @Test fun approvedPrivateStoreAndProviderWorkIndependentlyOfDraftFlag() {
        val data=publicFixturePdf();val record=store().save(plan(),data)
        assertTrue(record.approved);assertEquals(pdfSha256(data),record.pdfSha256)
        assertEquals(record,store().latest());assertArrayEquals(data,store().readPdf(record))
        val uri=store().contentUri(record)
        assertEquals("patient_approved_reports",uri.pathSegments.first())
        val info=real.packageManager.resolveContentProvider("${real.packageName}.fileprovider",PackageManager.GET_META_DATA)!!
        val provider=object:PatientPdfProvider() {override fun patientOwner()=current}
        provider.attachInfo(real,info)
        PdfRenderer(provider.openFile(uri,"r")!!).use { assertEquals(1,it.pageCount) }
        try {provider.openFile(uri,"w");fail("Provider allowed write")} catch (_:FileNotFoundException) {}
        current=ownerB
        try {provider.openFile(uri,"r");fail("Provider allowed another account")} catch (_:FileNotFoundException) {}
    }

    @Test fun accountSwitchCannotReusePrivateApprovedReference() {
        val record=store().save(plan(),publicFixturePdf());current=ownerB
        assertNull(store(ownerB).latest())
        try {store().readPdf(record);fail("Old patient remained authorized")} catch (_:IllegalStateException) {}
    }

    @Test fun staleInputsAndModifiedPrivateBytesAreRejected() {
        val record=store().save(plan(),publicFixturePdf());inputsCurrent=false
        try {store().readPdf(record);fail("Stale inputs allowed")} catch (_:IllegalStateException) {}
        inputsCurrent=true
        val files=File(root,"patient_approved_reports/${reportOwnerHash(ownerA)}").listFiles()!!.filter { it.extension=="pdf" }
        assertEquals(1,files.size);files.single().writeBytes("%PDF-1.4\nchanged\n%%EOF".toByteArray())
        try {store().readPdf(record);fail("Changed private bytes allowed")} catch (_:IllegalStateException) {}
    }

    @Test fun approvedPublicExportHasOwnNameAndAccountScopedReference() {
        Assume.assumeTrue(android.os.Build.VERSION.SDK_INT>=29)
        val data=publicFixturePdf();val record=store().save(plan(),data)
        val export=public().saveToDownloads(record,data) {store().assertCurrent(record)}
        uris+=android.net.Uri.parse(export.uri)
        assertTrue(export.displayName.startsWith("VedAmrit_Approved_Diet_Plan_"))
        assertEquals(export,public().latest())
        assertNull(PublicPdfDownloads(context,ownerA) {current}.latest())
        assertArrayEquals(data,real.contentResolver.openInputStream(uris.single())!!.use {it.readBytes()})
        current=ownerB
        assertNull(PublicPdfDownloads(context,ownerB,approvedReports=true) {current}.latest())
    }

    @Test fun changedPublicPdfCannotBeOpenedOrSharedAsApproved() {
        Assume.assumeTrue(android.os.Build.VERSION.SDK_INT>=29)
        val data=publicFixturePdf();val record=store().save(plan(),data)
        val export=public().saveToDownloads(record,data) {store().assertCurrent(record)}
        val uri=android.net.Uri.parse(export.uri);uris+=uri
        real.contentResolver.openOutputStream(uri,"w")!!.use {it.write("%PDF-1.4\nchanged\n%%EOF".toByteArray())}
        for (operation in listOf<()->String>({public().open(export) {}},{public().share(export) {}})) {
            try {operation();fail("Modified public bytes were authorized")} catch (_:IllegalStateException) {}
        }
    }

    @Test fun aPdfLookingHeaderAndChecksumCannotPublishAnUnreadableDocument() {
        val invalid="%PDF-1.4\nnot a PDF structure\n%%EOF".toByteArray()
        try { store().save(plan(),invalid);fail("Unreadable PDF was saved") } catch (_:IllegalStateException) {}
        assertNull(store().latest());assertNull(public().latest())
    }
}
