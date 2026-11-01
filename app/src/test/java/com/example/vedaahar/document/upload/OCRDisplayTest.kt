package com.example.vedaahar.document.upload

import com.google.gson.JsonParser
import org.junit.Assert.*
import org.junit.Test

class OCRDisplayTest {
    @Test fun queuedNullExtractionKeepsTheUploadContractReadable() {
        val queued = document("queued")
        val json = com.google.gson.Gson().toJsonTree(queued).asJsonObject
        json.add("extraction", com.google.gson.JsonNull.INSTANCE)
        val parsed = com.google.gson.Gson().fromJson(json, ServerMedicalDocument::class.java)
        assertEquals("queued", parsed.status)
        assertTrue(ocrDisplay(parsed).rawText.isEmpty())
    }
    private fun mapped(json: String) = ocrDisplay(document().copy(extraction = JsonParser.parseString(json).asJsonObject))
    @Test fun absentExtractionDoesNotInventMedicalValues() {
        val display = ocrDisplay(document())
        assertTrue(display.fields.isEmpty()); assertTrue(display.labs.isEmpty()); assertEquals("", display.rawText)
    }
    @Test fun sourceNamesDatesAndRawTextStayUnchanged() {
        val display = mapped("""{"fields":{"patient_name":"Avery Example","report_date":"unreadable"},"raw_text":"Actual synthetic source"}""")
        assertEquals(listOf("Patient name in document" to "Avery Example", "Report date" to "unreadable"), display.fields)
        assertEquals("Actual synthetic source", display.rawText)
    }
    @Test fun labInequalitiesAndMissingUnitsAreNotCoerced() {
        val display = mapped("""{"lab_results":[{"test_name":"Synthetic assay","result":"<0.5","unit":null}]}""")
        assertEquals(listOf("Test" to "Synthetic assay", "Reported result" to "<0.5"), display.labs.single())
    }
    @Test fun unsupportedFieldsDoNotBecomeClinicalClaims() {
        assertTrue(mapped("""{"fields":{"patient_id":"not-supported","diagnosis":"invented"}}""").fields.isEmpty())
    }
    @Test fun numericWrongTypesAreNotRenderedAsSourceStrings() {
        assertTrue(mapped("""{"fields":{"patient_name":123},"lab_results":[{"test_name":"X","result":1.0}]}""").fields.isEmpty())
    }
    @Test fun warningsRemainSourceWarnings() {
        val display = ocrDisplay(document().copy(warnings = listOf("Compare against original.")))
        assertEquals(listOf("Compare against original."), display.warnings)
    }
    @Test fun sectionDictionariesStayQuotedSourceData() {
        val display = mapped("""{"vitals":{"source_value":"97"},"medications":[]}""")
        assertEquals("Vitals quoted from source", display.sections.single().first)
        assertTrue(display.sections.single().second.contains("97"))
    }
}
