import os
from fastapi import FastAPI, File, UploadFile, HTTPException, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi import BackgroundTasks
from pydantic import BaseModel
import pandas as pd
import traceback
from settings import REFERENCE_VAT_DATA
from supp import extract_fields_from_pdf_bytes, validate_against_reference_data
from whatsapp import send_message
from reference_data import REFERENCE_DATA
import uvicorn


router = APIRouter()

class ExtractedFields(BaseModel):
    taxpayer_name_ar: str
    vat_number: str
    registration_date: str  # Effective Registration Date
    cr_number: str

class ValidationRow(BaseModel):
    field: str
    status: str  # VALIDATED / NOT VALIDATED
    extracted: str | None = None
    reference: str | None = None
    reason: str | None = None

class VerifyResponse(BaseModel):
    extracted: ExtractedFields
    rows: list[ValidationRow]
    overall: str  # PASS / FAIL

# Routes
@router.get("/health")
def health():
    return {"ok": True}


@router.post("/verify", response_model=VerifyResponse)
async def verify(background_tasks: BackgroundTasks, pdf: UploadFile = File(...)):
    try:
        if pdf.content_type != "application/pdf":
            raise HTTPException(status_code=415, detail="Only application/pdf is supported.")

        pdf_bytes = await pdf.read()
        extracted = extract_fields_from_pdf_bytes(pdf_bytes, filename=pdf.filename or "document.pdf")

        if not any(extracted.values()):
            raise HTTPException(status_code=422, detail="Could not extract fields from the document.")

        df = pd.DataFrame(REFERENCE_VAT_DATA).fillna("")
        rows, overall = validate_against_reference_data(extracted, df)

        # if overall == "PASS":
        #     match_row = next(
        #         (row for row in REFERENCE_DATA
        #          if row.get("vat_number") == extracted.get("vat_number") or row.get("cr_number") == extracted.get("cr_number")),
        #         None
        #     )
        #     if match_row and match_row.get("ph_number"):
        #         ph_number = match_row["ph_number"].strip()
        #         if not ph_number.startswith("+"):
        #             ph_number = f"+{ph_number}"
        #         background_tasks.add_task(send_message, ph_number, "Verification done successfully ✅")
        #         print(f"📤 WhatsApp message queued to {ph_number}")
        #     else:
        #         print("ℹ️ No phone number found in reference data for this record.")
        # Find recipient from reference data by VAT or CR
        match_row = next(
            (row for row in REFERENCE_DATA
            if row.get("vat_number") == extracted.get("vat_number") or row.get("cr_number") == extracted.get("cr_number")),
            None
        )

        if match_row and match_row.get("ph_number"):
            ph_number = match_row["ph_number"].strip()
            if not ph_number.startswith("+"):
                ph_number = f"+{ph_number}"

            # Build message based on result
            if overall == "PASS":
                msg = "Verification done successfully ✅"
            else:
                failed = [r["field"] for r in rows if r["status"] != "VALIDATED"]
                # keep it short but informative
                if failed:
                    msg = "Verification failed ❌. Fields not validated: " + ", ".join(failed)
                else:
                    msg = "Verification failed ❌."

            background_tasks.add_task(send_message, ph_number, msg)
            print(f"📤 WhatsApp message queued to {ph_number} | {msg}")
        else:
            print("ℹ️ No phone number found in reference data for this record.")


        return {"extracted": extracted, "rows": rows, "overall": overall}

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Internal error: {e}")

