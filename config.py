import os
from dotenv import load_dotenv
load_dotenv()
MODEL = os.getenv('MODEL', 'gpt-4o-mini')
API_BASE_URL = os.getenv('API_BASE_URL', 'http://127.0.0.1:8000')
CUSTOMER_ID = 'C101'  # Simulated authenticated session; never supplied by the LLM.
QUOTE_EXPIRY_SECONDS = 300
API_TIMEOUT = 5
