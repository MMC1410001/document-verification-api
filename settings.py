import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Import the Python data instead of CSV
from reference_data import REFERENCE_DATA
REFERENCE_VAT_DATA = REFERENCE_DATA