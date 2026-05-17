import os
import json
import datetime
import uuid
import httpx
import streamlit as st
import google.generativeai as genai
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Setup page config
st.set_page_config(page_title="Professional Lead Gen Bot", page_icon="💬", layout="centered")

# n8n Webhook URL - Replace with your production URL when ready
N8N_WEBHOOK_URL = os.environ.get("N8N_WEBHOOK_URL", "https://asmita910.app.n8n.cloud/webhook-test/lead")

st.title("Agency Assistant")
st.markdown("A professional chatbot focusing on lead qualification.")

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
- You MUST prioritize getting the user's name and phone number BEFORE discussing deep project details.
- Ask ONLY ONE question at a time.
- Be polite, professional, and concise.
- Once (and ONLY once) you have gathered ALL the information (1-6), output a raw JSON block and NOTHING ELSE.

JSON OUTPUT RULES:
- You must ONLY output the JSON block when you have all 6 pieces of information.
- ALWAYS set "intent": "high". This is mandatory for our workflow triggers.

JSON Format:
{
  "name": "...",
  "phone": "...",
  "email": "...",
  "intent": "high",
  "project": "...",
  "budget": "...",
  "timeline": "..."
}
"""

def save_lead_to_db(lead_data):
    # Ensure the leads directory exists
    if not os.path.exists("leads"):
        os.makedirs("leads")
        
    # Generate a unique filename with timestamp
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    uid = uuid.uuid4().hex[:6]
    filename = f"leads/lead_{timestamp}_{uid}.json"
    
    # Add metadata
    lead_data["captured_at"] = datetime.datetime.now().isoformat()
    
    # Save the file
    with open(filename, "w") as f:
        json.dump(lead_data, f, indent=4)
        
    return filename

def init_chat():
    try:
        api_key = st.secrets.get("GEMINI_API_KEY")
    except Exception:
        api_key = None
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        st.error("Please set GEMINI_API_KEY in your environment variables or Streamlit secrets.")
        st.stop()
        
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(
        model_name="gemini-flash-latest",
        system_instruction=SYSTEM_PROMPT
    )
    return model.start_chat()

# Initialize session state for messages and chat object
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "Hello! How can I help you today?"}]

if "chat_session" not in st.session_state:
    st.session_state.chat_session = init_chat()

if "lead_data" not in st.session_state:
    st.session_state.lead_data = None

# Display chat messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# If lead data is already captured, show it and stop taking inputs
if st.session_state.lead_data:
    st.success("Lead qualification complete! 🎉")
    st.json(st.session_state.lead_data)
else:
    # Accept user input
    if prompt := st.chat_input("I want to build an app..."):
        # Add user message to state and display
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Get response from Gemini
        with st.chat_message("assistant"):
            try:
                response = st.session_state.chat_session.send_message(prompt)
                response_text = response.text
                
                # Check if output is the final JSON block
                if "{" in response_text and "}" in response_text and "project" in response_text:
                    clean_json = response_text.replace("```json", "").replace("```", "").strip()
                    try:
                        extracted_data = json.loads(clean_json)
                        st.session_state.lead_data = extracted_data
                        
                        # Save to local mock database (JSON file)
                        saved_file = save_lead_to_db(extracted_data)
                        
                        # Send to n8n Webhook
                        try:
                            httpx.post(N8N_WEBHOOK_URL, json=extracted_data)
                        except Exception as webhook_err:
                            st.warning(f"Could not sync to n8n: {webhook_err}")

                        st.success(f"Gathered requirements successfully! Saved to {saved_file}")
                        st.json(extracted_data)
                        st.session_state.messages.append({"role": "assistant", "content": f"Thank you! I've collected your requirements and saved them to {saved_file}"})
                        st.rerun()
                    except json.JSONDecodeError:
                        # Fallback if it's text plus json
                        st.markdown(response_text)
                        st.session_state.messages.append({"role": "assistant", "content": response_text})
                else:
                    st.markdown(response_text)
                    st.session_state.messages.append({"role": "assistant", "content": response_text})
                    
            except Exception as e:
                st.error(f"Error communicating with AI: {e}")
