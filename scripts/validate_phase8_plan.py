"""Real authenticated sync/agentic/PDF checks for dedicated synthetic fixtures.

contrast: submits only to the NEW empty second test account. final: reads the
phone's own synchronized assessment and NEVER posts/replaces its assessment.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import time
from uuid import uuid4
import httpx
from pypdf import PdfReader
from validate_phase8_gateway import credentials, authenticated, run_info, OUT


def main(mode):
    run_info()
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=httpx.Timeout(240, connect=3)) as client:
        value = credentials()
        headers = {**authenticated(client,value,"other_identifier" if mode == "contrast" else "identifier"),
                   "X-VedAmrit-Draft-Preview":"1"}
        other = authenticated(client,value,"identifier" if mode == "contrast" else "other_identifier")
        report = {"mode":mode,"generation_mocked":False,"existing_patient_records_modified":False,"checks":{}}
        if mode == "contrast":
            assert client.get("/api/agentic/assessments/",headers=headers).json() == []
            profile = dict(name="Phase Eight Contrast Patient", age=45, gender="Male",height_cm="180",weight_kg="90",
                dietary_preference="vegetarian",goal="weight loss",activity_level="moderate",allergies=[],food_intolerances=[],
                foods_to_avoid=[],health_conditions=[],current_medicines=[],medicine_allergies=[],medication_restrictions=[],
                doctor_restrictions=[],pregnancy_information="not_applicable")
            response=client.put("/api/profile/",headers=headers,json=profile)
            assert response.status_code == 200
            canonical=json.loads((OUT/"kotlin-parity.json").read_text(encoding="utf-8"))["canonical"]
            submission=str(uuid4())
            body={"submission_id":submission,"assessment_profile":canonical}
            response=client.post("/api/agentic/assessments/",headers=headers,json=body)
            assert response.status_code == 201
            assessment=response.json()
            retry=client.post("/api/agentic/assessments/",headers=headers,json=body)
            assert retry.status_code == 200 and retry.json()["id"] == assessment["id"]
            assert len(client.get("/api/agentic/assessments/",headers=headers).json()) == 1
            report["checks"]["sync_idempotent_201_then_200"] = True
        else:
            response=client.get("/api/agentic/assessments/latest/",headers=headers)
            assert response.status_code == 200, "Android has not synced its completed assessment"
            assessment=response.json()
            phone=json.loads((OUT/"phone-assessment.json").read_text(encoding="utf-8"))["canonical"]
            for part in ("prakriti","vikriti","agni"):
                assert assessment[part+"_result"] == phone[part+"_result"]
            report["checks"]["android_canonical_matches_django_exactly"] = True
        profile=client.get("/api/profile/",headers=headers).json()
        report.update(assessment_id=assessment["id"],assessment_version=assessment["assessment_version"],profile_version=profile["profile_version"])
        if mode == "contrast":
            assert client.get("/api/agentic/plans/",headers=headers).json() == [], "Never replace an existing plan in this probe"
            generation=str(uuid4())
            body=dict(generation_id=generation,assessment_id=assessment["id"],assessment_version=assessment["assessment_version"],
                      profile_version=profile["profile_version"],plan_days=7)
            start=time.monotonic()
            response=client.post("/api/agentic/plans/",headers=headers,json=body)
            report.update(generation_status=response.status_code,generation_seconds=round(time.monotonic()-start,3))
        else:
            plans=client.get("/api/agentic/plans/",headers=headers).json()
            assert len(plans)==1, "Generate exactly one plan through Android first"
            response=client.get(f'/api/agentic/plans/{plans[0]["id"]}/',headers=headers)
            generation=response.json()["generation_id"]
            report.update(generation_trigger="Android UI",detail_response_status=response.status_code)
        if response.status_code != (201 if mode == "contrast" else 200):
            report["failure"]=response.json()
            (OUT/(mode+"-plan.json")).write_text(json.dumps(report,indent=2),encoding="utf-8")
            print(json.dumps({"mode":mode,"generation_status":response.status_code,"stage":"generation failed"}),flush=True)
            return
        plan=response.json()
        (OUT/(mode+"-plan-payload.json")).write_text(json.dumps(plan,indent=2),encoding="utf-8")
        report.update(plan_id=plan["id"],doctor_status=plan["doctor_status"],validation_status=plan["validation_status"],
            draft_pdf_available=plan["draft_pdf_available"],draft_pdf_block_reasons=plan.get("draft_pdf_block_reasons"),
            inputs_current=plan["inputs_current"],draft_label=plan["draft_label"],rag_status=plan.get("rag_status"))
        assert plan["assessment_id"] == assessment["id"] and plan["assessment_version"] == assessment["assessment_version"]
        assert plan["profile_version"] == profile["profile_version"] and plan["doctor_status"] == "PENDING"
        assert plan["inputs_current"] and "Not Doctor Reviewed" in plan["draft_label"]
        assert client.get(f'/api/agentic/plans/{plan["id"]}/',headers=other).status_code == 404
        final=client.get(f'/api/agentic/plans/{plan["id"]}/report/',headers=headers)
        assert final.status_code == 409
        report["checks"].update(other_patient_plan_404=True,unapproved_final_report_409=True)
        status=client.get('/api/agentic/generations/'+generation+'/',headers=headers)
        assert status.status_code == 200 and status.json()["plan_id"] == plan["id"]
        report["checks"]["generation_status_restoration"] = True
        if plan["diet_plan"] and plan["lifestyle_plan"]:
            diet=plan["diet_plan"]
            report["diet_top_level_fields"]=list(diet)
            report["lifestyle_top_level_fields"]=list(plan["lifestyle_plan"])
            report["checks"]["persisted_nonempty_diet_and_lifestyle"] = True
        t0=time.monotonic()
        pdf=client.get(f'/api/agentic/plans/{plan["id"]}/draft-pdf/',headers=headers)
        report.update(pdf_http_status=pdf.status_code,pdf_seconds=round(time.monotonic()-t0,3))
        if pdf.status_code == 200:
            assert pdf.headers["content-type"].startswith("application/pdf") and pdf.content.startswith(b"%PDF-")
            reader=PdfReader(io.BytesIO(pdf.content)); pages=[page.extract_text() for page in reader.pages]
            text="\n".join(pages)
            assert all("AI-GENERATED DRAFT" in page and "NOT DOCTOR REVIEWED" in page for page in pages)
            assert profile["name"] in text
            assert all(f'Day {i} - Meal schedule' in text for i in range(1,8))
            report.update(pdf_bytes=len(pdf.content),pdf_pages=len(pages),pdf_sha256=hashlib.sha256(pdf.content).hexdigest())
            report["checks"].update(draft_label_on_every_pdf_page=True,patient_name_in_pdf=True,seven_days_in_pdf=True)
            (OUT/(mode+"-personalized-draft.pdf")).write_bytes(pdf.content)
        else:
            report["pdf_failure"]=pdf.json()
        (OUT/(mode+"-plan.json")).write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps({k:report[k] for k in ("mode","plan_id","validation_status","pdf_http_status")}),flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("mode",choices=("contrast","final"));main(parser.parse_args().mode)
