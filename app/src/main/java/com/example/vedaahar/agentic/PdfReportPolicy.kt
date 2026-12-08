package com.example.vedaahar.agentic

import com.example.vedaahar.network.dto.WellnessPlanResponse

fun pdfAvailabilityMessage(plan: WellnessPlanResponse?): String = when (plan?.doctorStatus) {
    "PENDING" -> "Pending doctor review. Any available AI draft is not doctor-approved."
    "REJECTED" -> "Report rejected. An approved PDF is not available for this version."
    "CHANGES_REQUESTED" -> "Revision required. Refresh the plan for current review and approval."
    "APPROVED" -> if (approvedPdfEligible(plan)) "Doctor-approved report, version ${plan.version}."
                  else "Approval is no longer current. Refresh the plan before downloading."
    else -> "Generate or refresh your personalized report to check PDF availability."
}

fun savedPdfMatches(record: DownloadedDraft, plan: WellnessPlanResponse?, approved: Boolean): Boolean =
    plan != null && record.planId == plan.id && record.planVersion == plan.version && record.approved == approved &&
        record.assessmentId == plan.assessmentId && record.assessmentVersion == plan.assessmentVersion &&
        record.profileVersion == plan.profileVersion && (!approved ||
            (approvedPdfEligible(plan) && record.contentFingerprint == plan.contentFingerprint))
