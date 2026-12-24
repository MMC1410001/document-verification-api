

# ----------------------------X-----------------------------------------------X------------------------------------


from dotenv import load_dotenv
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
import os
import json
import requests
import datetime
from reference_data import REFERENCE_DATA 
import pandas as pd
from supp import validate_against_reference_data 
from settings import REFERENCE_VAT_DATA# Your VAT records

load_dotenv()

LOG_FILE = "whatsapp.log"

router = APIRouter()

WHATSAPP_API_URL = os.getenv("WHATSAPP_API_URL", "https://graph.facebook.com/v21.0")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")



# ---------- Pydantic models for webhook ----------
class WhatsAppMessage(BaseModel):
    from_: str = Field(alias="from")
    type: str
    text: dict | None = None

    model_config = {"populate_by_name": True}


class WhatsAppChangeValue(BaseModel):
    messages: list[WhatsAppMessage] | None = None


class WhatsAppChange(BaseModel):
    field: str
    value: WhatsAppChangeValue


class WhatsAppEntry(BaseModel):
    changes: list[WhatsAppChange]


class WhatsAppWebhook(BaseModel):
    object: str
    entry: list[WhatsAppEntry]




def send_template_message(to: str, template_name: str = "hello_world"):
    headers = {
        "Authorization": f"Bearer " + WHATSAPP_ACCESS_TOKEN,
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "en_US"}
        }
    }
    response = requests.post(
        f"{WHATSAPP_API_URL}/{PHONE_NUMBER_ID}/messages",
        headers=headers,
        json=payload
    )
    print("📨 Template response:", response.status_code, response.text)
    response.raise_for_status()




def send_message(to: str, text: str):
    """
    Send a WhatsApp text message using Meta's Cloud API.

    Args:
        to (str): Recipient phone number in international format (e.g., +91 90000 00000)
        text (str): Message body
    """
    if not WHATSAPP_ACCESS_TOKEN or not PHONE_NUMBER_ID:
        raise RuntimeError("WhatsApp API credentials are missing in environment variables.")

    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text}
    }

    # Send request
    timestamp = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    response = requests.post(
        f"{WHATSAPP_API_URL}/{PHONE_NUMBER_ID}/messages",
        headers=headers,
        json=payload,
        timeout=10
    )

    # Print full response for debugging
    print("📨 Status code:", response.status_code)
    print("📨 Response text:", response.text)


    # Only raise error after printing details
    response.raise_for_status()

# ---------- GET webhook verify ----------
@router.get("/webhook")
async def verify_webhook(request: Request):
    verify_token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if verify_token == os.getenv("WEBHOOK_VERIFY_TOKEN"):
        return PlainTextResponse(content=challenge)
    else:
        raise HTTPException(status_code=403, detail="Invalid verify token")


# ---------- POST webhook with VAT logic ----------
@router.post("/webhook")
async def webhook(request: Request):
    data = await request.json()
    print("📥 Incoming WhatsApp Payload:", json.dumps(data, indent=2))

    webhook_data = WhatsAppWebhook(**data)

    if webhook_data.object != "whatsapp_business_account":
        return {"status": "ignored"}

    for entry in webhook_data.entry:
        for change in entry.changes:
            if change.field != "messages" or not change.value.messages:
                continue

            for message in change.value.messages:
                wa_id = message.from_
                msg_type = message.type

                if msg_type == "text" and message.text:
                    user_text = message.text.get("body", "").strip()
                    print(f"💬 Text message from {wa_id}: {user_text}")

                    # ---- VAT verification logic ----
                    matched = None
                    for record in REFERENCE_DATA:
                        if (
                            record.get("vat_number") == user_text
                            or record.get("cr_number") == user_text
                        ):
                            matched = record
                            break


                    if matched:
                        # Prepare extracted dict for validation
                        extracted = {
                            "taxpayer_name_ar": matched.get("taxpayer_name_ar", ""),
                            "vat_number": matched.get("vat_number", ""),
                            "registration_date": matched.get("registration_date", ""),
                            "cr_number": matched.get("cr_number", "")
                        }

                        df = pd.DataFrame(REFERENCE_VAT_DATA).fillna("")
                        rows, overall = validate_against_reference_data(extracted, df)

                        if overall == "PASS":
                            send_message(
                                wa_id,
                                f"✅ VAT document verified successfully for {matched['taxpayer_name_ar']}\nVAT: {matched['vat_number']}\nCR: {matched['cr_number']}"
                            )
                        else:
                            send_message(
                                wa_id,
                                f"⚠️ VAT document found but failed verification for {matched['taxpayer_name_ar']}."
                            )
                    else:
                        send_message(
                            wa_id,
                            "❌ No matching VAT/CR record found. Please check your details and try again."
                        )


    return {"status": "ok"}


