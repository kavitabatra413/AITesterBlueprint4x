
import os
import json
import urllib.request
import urllib.error
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    print("ERROR: GROQ_API_KEY was not loaded. Check your .env file.")
    raise SystemExit

print("API key loaded:", bool(api_key))
print("API key length:", len(api_key))

url = "https://api.groq.com/openai/v1/models"

request = urllib.request.Request(
    url,
    headers={"Authorization": f"Bearer {api_key}"}
)

try:
    with urllib.request.urlopen(request) as response:
        result = json.loads(response.read().decode())

    print("\nAvailable models:")
    for model in result.get("data", []):
        print(model["id"])

except urllib.error.HTTPError as e:
    print("\nHTTP Status:", e.code)
    print("Groq error details:")
    print(e.read().decode())

except Exception as e:
    print("Other error:", e)
