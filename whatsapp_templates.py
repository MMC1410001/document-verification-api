# import os
# import requests
# import json

# WHATSAPP_API_URL = "https://graph.facebook.com/v19.0"
# WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
# WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
# WHATSAPP_FLOW_NAME = os.getenv("Pharma")  # default to "Pharma"
# WHATSAPP_FLOW_ID = os.getenv("W715867638024887")  # optional

# HEADERS = {
#     "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
#     "Content-Type": "application/json"
# }


# def send_flow(wa_id: str):
#     """Send Meta WhatsApp Flow: uses flow_id if given, otherwise falls back to published name"""
#     flow_payload = {
#         "messaging_product": "whatsapp",
#         "to": wa_id,
#         "type": "interactive",
#         "interactive": {
#             "type": "flow",
#             "body": {
#                 "text": "Let's begin. Please select product and region."
#             },
#             "flow": {
#                 "language": {"code": "en_US"}
#             }
#         }
#     }

#     if WHATSAPP_FLOW_ID:
#         flow_payload["interactive"]["flow"]["flow_id"] = WHATSAPP_FLOW_ID
#     else:
#         flow_payload["interactive"]["flow"]["name"] = WHATSAPP_FLOW_NAME

#     url = f"{WHATSAPP_API_URL}/{WHATSAPP_PHONE_NUMBER_ID}/messages"

#     print("📤 Payload sent:", json.dumps(flow_payload, indent=2))
#     print(f"🌐 Sending to: {url}")

#     response = requests.post(url, headers=HEADERS, json=flow_payload)

#     print(f"📥 Meta Response: {response.status_code} - {response.text}")
#     return response


import os, requests, json

WHATSAPP_API_URL = "https://graph.facebook.com/v19.0"
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
WHATSAPP_FLOW_NAME = ("Pharma")
WHATSAPP_FLOW_ID = os.getenv("WHATSAPP_FLOW_ID")  # optional

HEADERS = {
  "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
  "Content-Type": "application/json"
}

def send_flow(to: str, greeting_name: str = ""):
    flow_id = os.getenv("FLOW_ID")
    flow_token = os.getenv("FLOW_TOKEN")
    block_id = os.getenv("FLOW_BLOCK_ID", "start")

    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "flow",
            "header": {"type": "text", "text": "Let's get started"},
            "body": {
                "text": f"Hi {greeting_name}, please fill out this short form."
                        if greeting_name else
                        "Please fill out this short form."
            },
            "footer": {"text": "PharmaAI"},
            "action": {
                "name": "flow",
                "parameters": {
                    "flow_id": flow_id,
                    "flow_token": flow_token,
                    "block_id": block_id,
                    "flow_cta": "Start"
                }
            }
        }
    }

    resp = requests.post(
        f"{WHATSAPP_API_URL}/{WHATSAPP_PHONE_NUMBER_ID}/messages",
        headers=headers,
        json=payload,
        timeout=10
    )

    print("📦 Flow Payload:", json.dumps(payload, indent=2))
    print("📨 Flow push response:", resp.status_code, resp.text)
    resp.raise_for_status()
