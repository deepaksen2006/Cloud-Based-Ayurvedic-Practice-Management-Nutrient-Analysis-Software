# Personalized diet PDF download repair

Date: 1 November 2026, Asia/Calcutta.

## Confirmed causes

The phone could reach Django and retrieve its own saved plan. The plan's export eligibility was false because known medical-condition, medicine and clinical-instruction reconciliation warnings blocked draft PDF export. The plan itself had completed successfully; generating another plan was unnecessary.

During final phone verification, the current account also had unfinished local assessment edits (`ready=false`, all three components marked as editing). Android correctly refused to construct a generation/current-plan request from that incomplete state. This is separate from backend PDF eligibility. Those edits were preserved, rather than overwritten with the server's older assessment.

## Changes

- `backend/apps/agentic_reports/draft_pdf.py` permits a development-only doctor-review copy when the clinical reconciliation warnings exactly match known pipeline messages associated with saved inputs. It retains the warnings and adds **FOR DOCTOR REVIEW ONLY - NOT APPROVED FOR USE** to the first page and every page header, with an explicit instruction to await clinical review before following recommendations.
- Unknown warnings, unknown safety inputs, unsafe ingredients, failed nutrition, stale profile/assessment lineage, unresolved pregnancy context, lifestyle safety flags and authorization/development-preview gates still block export. Known clinical warnings do not exempt ingredients from deterministic restriction checks.
- `backend/apps/agentic_reports/test_draft_pdf.py` verifies the review-copy PDF, every-page warning, retained clinical input/warnings, unchanged pending approval, blocked final report, and continued rejection of unrelated warnings and restricted ingredient aliases (whey and groundnuts).
- Reloaded Django through the existing local runtime supervisor. No Android APK change, migration, assessment synchronization, profile edit or new real generation was performed for this repair.

## Verification evidence

| Check | Result |
| --- | --- |
| Isolated Django regression suite: PDF, draft generation and patient completeness | 37 tests run: 34 passed, 3 opt-in real-graph tests skipped. `build/pdf-download-repair/regressions.log` |
| Synthetic clinical PDF layout | 10 pages; rendered with existing PyMuPDF. First/safety pages visually inspected; warnings are legible and do not overlap content. Every page has both draft and review-only headers. Poppler was unavailable. |
| Live authenticated plan/PDF retrieval using the phone's existing session | Plan #6 returned HTTP 200, current inputs, `draft_pdf_available=true`; draft PDF returned HTTP 200, `application/pdf`, valid PDF signature, 60,145 bytes, 11 pages. No credentials or patient medical contents were recorded in this audit. |
| Phone file | Saved the authenticated response via ADB to `/sdcard/Download/VedAmrit/VedAmrit_Diet_Plan_6_v1_1793519856781_fde1daac.pdf`. Read-back bytes exactly matched the response; Android's media index contains the file. |
| Approval | Still `PENDING`; final `/report/` endpoint returned HTTP 409; review-only label present on all 11 pages. |
| Preservation | Full database row fingerprints unchanged across download verification for profiles, assessments, runs, plans and final reports. All 49 existing phone preference files byte-identical before/after. Counts remained 8 profiles, 6 assessments, 7 runs, 6 plans, 0 final reports. No database reset or deletion. |

Sanitized live verification: `build/pdf-download-repair/device-download-verification.json`. The real patient PDF was not retained in the repository; the temporary host transfer copy was removed automatically.

## Remaining limitations

The actual in-app button-to-public-download flow was **not** validated in the phone's current editing state. The report was retrieved through the authenticated endpoint and saved onto the phone without changing its local assessment progress. Completing and syncing those edits is required before the existing screen can request a plan for the edited assessment; if the assessment changes, a new current plan is required. This repair does not waive that guard or silently reuse old assessment results as new ones.

Export remains an opt-in development preview. This is a review document, not clinical clearance, a prescription, a validated medication-interaction engine or a doctor-approved final report.
