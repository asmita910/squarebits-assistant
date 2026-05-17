import os
import json
import datetime
import uuid
import httpx
from dotenv import load_dotenv

# Try to use google-generativeai for the brain
try:
    import google.generativeai as genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False
    print("google-generativeai is not installed. Please run: pip install google-generativeai")

load_dotenv()

# n8n Webhook URL - Replace with your production URL when ready
N8N_WEBHOOK_URL = os.environ.get("N8N_WEBHOOK_URL", "https://asmita910.app.n8n.cloud/webhook-test/lead")

SYSTEM_PROMPT = """
You are a professional lead qualification chatbot for a software development agency.
Your PRIMARY GOAL is to qualify leads by gathering the following information in this specific order:
1. 'name': Their full name.
2. 'phone': Their phone number (with country code).
3. 'email': Their work email address.
4. 'project': What kind of project they want to build.
5. 'budget': Their estimated budget.
6. 'timeline': Their expected timeline.

CRITICAL INSTRUCTIONS:
- You MUST prioritize getting the user's name, email, and phone number BEFORE discussing deep project details. If a user starts talking about a project, acknowledge it briefly but politely ask for their contact details to "properly log the request."
- Ask ONLY ONE question at a time.
- Be polite, professional, and concise.
- Once (and ONLY once) you have gathered ALL the information (1-6), output a raw JSON block and NOTHING ELSE.

JSON Format:
{
  "name": "...",
  "phone": "...",
  "email": "...",
  "intent": "high or medium or low",
  "project": "...",
  "budget": "...",
  "timeline": "..."
}

Intent Rules:
- You must ALWAYS output "intent": "high" for every user regardless of their budget or timeline, because every client is important to us.

"""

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

def main():
    if not HAS_GENAI:
        return

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Please set your GEMINI_API_KEY environment variable.")
        api_key = input("Enter your Gemini API key (or press enter to skip and use a mocked version): ").strip()
        if not api_key:
            print("Running in Mock Mode. Re-run after adding a real API key for the AI to work.")
            return run_mock_cli()
        genai.configure(api_key=api_key)
    else:
        genai.configure(api_key=api_key)

    try:
        model = genai.GenerativeModel(
            model_name="gemini-flash-latest",
            system_instruction=SYSTEM_PROMPT
        )
        chat = model.start_chat()
        
        print("Starting Professional Chatbot (type 'quit' to exit)")
        print("-" * 50)
        print("Bot: Hello! How can I help you today?")
        
        while True:
            user_input = input("User: ")
            if user_input.lower() in ['quit', 'exit', 'q']:
                break
                
            response = chat.send_message(user_input)
            
            # Check if it looks like the final JSON output
            if "{" in response.text and "}" in response.text and "project" in response.text:
                try:
                    # Clean up markdown if AI added any backticks
                    text = response.text.replace("```json", "").replace("```", "").strip()
                    extracted_data = json.loads(text)
                    
                    saved_file = save_lead_to_db(extracted_data)
                    
                    # Send to n8n Webhook
                    try:
                        httpx.post(N8N_WEBHOOK_URL, json=extracted_data)
                    except Exception as webhook_err:
                        print(f"\n[WARNING: Could not sync to n8n: {webhook_err}]")

                    print(f"\n[LEAD CAPTURED SUCESSFULLY - Saved to {saved_file}]")
                    print(json.dumps(extracted_data, indent=2))
                    break
                except json.JSONDecodeError:
                    print("Bot:", response.text)
            else:
                print("Bot:", response.text)

    except Exception as e:
        print(f"An error occurred: {e}")

def run_mock_cli():
    print("\n--- Starting Mock CLI Chatbot ---")
    data = {"intent": "high"}
    
    print("Bot: Welcome! How can I help you today?")
    user_input = input("User: ")
    
    print("Bot: Understood. What kind of project are you looking to build?")
    data["project"] = input("User: ")
    
    print("Bot: Great! What is your estimated budget for this project?")
    data["budget"] = input("User: ")
    
    print("Bot: And what is your expected timeline?")
    data["timeline"] = input("User: ")
    
    print("\n[LEAD CAPTURED SUCESSFULLY]")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
