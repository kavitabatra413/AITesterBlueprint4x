
import os
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

client = Groq(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url=os.getenv("GROQ_BASE_URL")
)

print("Base URL:", client.base_url)

try:
    models = client.models.list()
    for model in models.data:
        print(model.id)

except Exception as e:
    print("Error:", e)
