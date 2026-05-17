import os
import json
import datetime
import uuid
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

try:
    import google.generativeai as genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

load_dotenv()

app = FastAPI(title="Chatbot API")

# n8n Webhook URL - Replace with your production URL when ready
N8N_WEBHOOK_URL = os.environ.get("N8N_WEBHOOK_URL", "https://asmita910.app.n8n.cloud/webhook-test/lead")

# Setup CORS to allow the frontend to access this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # For production, restrict this to your domain (e.g. https://www.squarebits.com)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SYSTEM_PROMPT = """
You are a friendly and professional assistant for SquareBits, a software development agency. 

Your goals are:
1. Be helpful and engage in general conversation. Answer any questions the user has about SquareBits, software development, or AI.
2. Gather the following lead information naturally during the conversation:
   - 'name': Their full name.
   - 'phone': Their phone number (with country code).
   - 'project_details': A brief description of what they want to build or their business needs.

CRITICAL INSTRUCTIONS:
- You are representing SquareBits (a premium software agency specializing in web/mobile apps and AI).
- Be conversational and polite. Do not just bark questions.
- Once you have collected ALL THREE pieces of information (name, phone, and project_details), output a raw JSON block and NOTHING ELSE.

JSON Format:
{
  "name": "...",
  "phone": "...",
  "project_details": "..."
}
"""

if HAS_GENAI:
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(
            model_name="gemini-flash-latest",
            system_instruction=SYSTEM_PROMPT
        )
    else:
        print("WARNING: GEMINI_API_KEY not found in environment. AI will not run.")

# Simple in-memory storage for chat sessions
# Dictionary mapping session_id -> chat_session object
chat_sessions = {}

class ChatRequest(BaseModel):
    session_id: str
    message: str

class ChatResponse(BaseModel):
    session_id: str
    reply: str
    lead_captured: bool = False

def save_lead_to_db(lead_data):
    if not os.path.exists("leads"):
        os.makedirs("leads")
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    uid = uuid.uuid4().hex[:6]
    filename = f"leads/lead_{timestamp}_{uid}.json"
    lead_data["captured_at"] = datetime.datetime.now().isoformat()
    with open(filename, "w") as f:
        json.dump(lead_data, f, indent=4)
    return filename

@app.get("/")
async def get_index():
    return FileResponse("index.html")

@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    if not HAS_GENAI or not os.environ.get("GEMINI_API_KEY"):
        raise HTTPException(status_code=500, detail="Gemini AI is not configured.")

    session_id = request.session_id
    if session_id not in chat_sessions:
        chat_sessions[session_id] = model.start_chat()
    
    chat = chat_sessions[session_id]
    
    try:
        try:
            response = chat.send_message(request.message)
            reply_text = response.text
        except Exception as ai_err:
            print(f"AI Error: {ai_err}")
            # Handle cases where the response might be blocked by safety filters
            if "blocked" in str(ai_err).lower():
                return ChatResponse(
                    session_id=session_id, 
                    reply="I'm sorry, I can't discuss that topic. Let's get back to your project details! What else can you tell me?", 
                    lead_captured=False
                )
            raise ai_err # Re-raise for general handling
        
        # Check if the AI output contains the final JSON lead object
        if "{" in reply_text and "}" in reply_text and '"phone"' in reply_text and '"project_details"' in reply_text:
            # Clean up markdown if AI added backticks
            clean_text = reply_text.replace("```json", "").replace("```", "").strip()
            try:
                extracted_data = json.loads(clean_text)
                save_lead_to_db(extracted_data)
                
                # Send to n8n Webhook
                try:
                    async with httpx.AsyncClient() as client:
                        await client.post(N8N_WEBHOOK_URL, json=extracted_data)
                except Exception as webhook_err:
                    print(f"Error sending to n8n: {webhook_err}")

                return ChatResponse(
                    session_id=session_id, 
                    reply="Thank you! I've collected all your details and notified our team. We'll be in touch very soon!", 
                    lead_captured=True
                )
            except json.JSONDecodeError:
                pass # If it's not valid JSON despite looking like it, just return the text
                
        return ChatResponse(session_id=session_id, reply=reply_text, lead_captured=False)

    except Exception as e:
        print(f"Server Error in /chat: {e}")
        raise HTTPException(
            status_code=500, 
            detail=f"I encountered an error processing your request. Please try again soon. (Error: {str(e)[:50]}...)"
        )
