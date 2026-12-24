import re
import tempfile
import os
import json
import google.generativeai as genai
import pandas as pd
from typing import Dict
from rapidfuzz import fuzz
from settings import GEMINI_API_KEY

# Normalization functions from normalize.py
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦۷۸۹", "0123456789")  # includes Persian-like glyphs ۷۸۹ as well

def norm_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()

def normalize_digits(s: str) -> str:
    return (s or "").translate(ARABIC_DIGITS)

def normalize_name_ar(s: str) -> str:
    s = normalize_digits(s or "")
    s = re.sub(r"ـ", "", s)  # remove tatweel
    # unify alef/ya variants
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    return norm_spaces(s)

def norm_date(s: str) -> str:
    """
    Accepts DD/MM/YYYY or YYYY-MM-DD and returns YYYY-MM-DD for matching.
    """
    s = normalize_digits(s or "")
    m = re.search(r"(\d{2})[^\d](\d{2})[^\d](\d{4})", s)  # DD/MM/YYYY
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    m = re.search(r"(\d{4})[^\d](\d{2})[^\d](\d{2})", s)  # YYYY-MM-DD
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return norm_spaces(s)

def normalize_extracted(rec: dict) -> dict:
    vat = normalize_digits(rec.get("vat_number", ""))
    cr = normalize_digits(rec.get("cr_number", ""))
    return {
        "taxpayer_name_ar_norm": normalize_name_ar(rec.get("taxpayer_name_ar", "")),
        "vat_number": re.search(r"\d{8,20}", vat).group(0) if re.search(r"\d{8,20}", vat) else "",
        "registration_date": norm_date(rec.get("registration_date", "")),
        "cr_number": re.search(r"\d{6,20}", cr).group(0) if re.search(r"\d{6,20}", cr) else "",
    }

def normalize_reference_row(row: dict) -> dict:
    return {
        "taxpayer_name_ar_norm": normalize_name_ar(row.get("taxpayer_name_ar", "")),
        "vat_number": re.search(r"\d{8,20}", normalize_digits(row.get("vat_number", "")) or "").group(0)
                      if re.search(r"\d{8,20}", normalize_digits(row.get("vat_number", "")) or "") else "",
        "registration_date": norm_date(row.get("registration_date", "")),
        "cr_number": re.search(r"\d{6,20}", normalize_digits(row.get("cr_number", "")) or "").group(0)
                      if re.search(r"\d{6,20}", normalize_digits(row.get("cr_number", "")) or "") else "",
    }

# Gemini client functions from gemini_client.py
def get_model(name: str = "gemini-1.5-flash"):
    """
    Configure the Gemini SDK and return a model instance.
    """
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set. Put it in your .env file.")
    genai.configure(api_key=GEMINI_API_KEY)
    return genai.GenerativeModel(name)

def upload_pdf(pdf_bytes: bytes, filename: str = "document.pdf"):
    """
    Save the PDF bytes to a temp file, upload to Gemini, then delete the temp file.
    """
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(pdf_bytes)
            tmp_path = tmp.name
        file = genai.upload_file(path=tmp_path, display_name=filename)
        return file
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass  # ignore cleanup errors

def extract_json_from_text(text: str) -> dict:
    """
    Extract JSON from a model response that might include extra text.
    """
    text = (text or "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        return {}
    try:
        return json.loads(text[start:end+1])
    except Exception:
        return {}

# Field extraction from fields_extractor_gemini.py
PROMPT = """
You are extracting fields from a Saudi VAT Registration Certificate (Arabic/English).
Return ONLY valid JSON with these keys (no extra text):

{
  "taxpayer_name_ar": "Arabic taxpayer name as printed",
  "vat_number": "15-digit VAT number",
  "registration_date": "DD/MM/YYYY (this must be the Effective Registration Date)",
  "cr_number": "10-digit CR number"
}

CRITICAL RULES:
- "registration_date" must be the value labeled **Effective Registration Date** (Arabic label: "تاريخ نفاذ التسجيل").
- Do NOT return the certificate issuance date, and do NOT use the line "VAT registered on ...".
- If multiple dates exist, choose the one explicitly labeled **Effective Registration Date / تاريخ نفاذ التسجيل**.
- Keep taxpayer name in Arabic exactly as printed (no translation).
- If a field is missing/unclear, return an empty string for that field.
- No keys beyond the four listed. No explanations.
"""

def extract_fields_from_pdf_bytes(pdf_bytes: bytes, filename: str = "document.pdf") -> Dict[str, str]:
    """
    Uploads the PDF to Gemini File API and prompts for the 4 fields.
    'registration_date' here is defined as the **Effective Registration Date**.
    """
    model = get_model()
    file = upload_pdf(pdf_bytes, filename)
    resp = model.generate_content([file, PROMPT])
    data = extract_json_from_text(resp.text or "")
    return {
        "taxpayer_name_ar": data.get("taxpayer_name_ar", ""),
        "vat_number": data.get("vat_number", ""),
        "registration_date": data.get("registration_date", ""),
        "cr_number": data.get("cr_number", ""),
    }

# Validation from validator.py
FUZZY_NAME_THRESHOLD = 90  # adjust if needed

def validate_against_reference_data(extracted_raw: dict, df: pd.DataFrame):
    ex = normalize_extracted(extracted_raw)
    rows = df.fillna("").to_dict("records")
    refs = [normalize_reference_row(r) for r in rows]

    # Find candidate reference row by VAT, else by CR
    candidates = []
    if ex["vat_number"]:
        candidates = [r for r in refs if r["vat_number"] == ex["vat_number"]]
    if not candidates and ex["cr_number"]:
        candidates = [r for r in refs if r["cr_number"] == ex["cr_number"]]

    result_rows = []
    if not candidates:
        # No matching reference row → mark all fields as NOT VALIDATED
        for f in ["taxpayer_name_ar", "vat_number", "registration_date", "cr_number"]:
            result_rows.append({"field": f, "status": "NOT VALIDATED", "reason": "NO_REFERENCE_ROW"})
        return result_rows, "FAIL"

    ref = candidates[0]

    # Exact fields: vat_number, registration_date, cr_number
    def exact(field):
        ok = ex[field] and (ex[field] == ref[field])
        return "VALIDATED" if ok else "NOT VALIDATED", ex[field], ref[field]

    for field in ["vat_number", "registration_date", "cr_number"]:
        status, ev, rv = exact(field)
        result_rows.append({
            "field": field, "status": status,
            "extracted": ev, "reference": rv,
            "reason": "" if status == "VALIDATED" else "MISMATCH_OR_EMPTY"
        })

    # Fuzzy field: taxpayer_name_ar (Arabic)
    score = 0
    if ex["taxpayer_name_ar_norm"] and ref["taxpayer_name_ar_norm"]:
        score = fuzz.token_sort_ratio(ex["taxpayer_name_ar_norm"], ref["taxpayer_name_ar_norm"])
    status = "VALIDATED" if score >= FUZZY_NAME_THRESHOLD else "NOT VALIDATED"
    result_rows.append({
        "field": "taxpayer_name_ar",
        "status": status,
        "extracted": ex["taxpayer_name_ar_norm"],
        "reference": ref["taxpayer_name_ar_norm"],
        "reason": "" if status == "VALIDATED" else f"LOW_SIMILARITY({score})"
    })

    overall = "PASS" if all(r["status"] == "VALIDATED" for r in result_rows) else "FAIL"
    return result_rows, overall