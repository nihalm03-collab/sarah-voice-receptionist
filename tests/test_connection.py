# Import AsyncSarvamAI from sarvamai.
# Inside your successful API-key check, create a client using api_key.
# Print a success message if the client is initialized.

import os
from dotenv import load_dotenv
from sarvamai import AsyncSarvamAI

load_dotenv()

api_key=os.getenv("SARVAM_API_KEY")

if api_key:
    client=AsyncSarvamAI(api_subscription_key=api_key)
    print("API key loaded successfully")
else:
    print("API key not found")



