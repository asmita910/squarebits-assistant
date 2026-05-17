import os
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()
api_key = os.environ.get("GEMINI_API_KEY")
print("API Key loaded:", bool(api_key))

genai.configure(api_key=api_key)
try:
    model = genai.GenerativeModel(
        model_name="gemini-flash-latest",
        system_instruction="Hello"
    )
    chat = model.start_chat()
    response = chat.send_message("Hi")
    print(response.text)
except Exception as e:
    import traceback
    traceback.print_exc()
