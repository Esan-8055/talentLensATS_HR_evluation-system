import os
import google.generativeai as genai

# Your Gemini API key (testing only — set GEMINI_API_KEY in .env)
genai.configure(api_key=os.getenv("GEMINI_API_KEY", "your_api_key_here"))

try:
    model = genai.GenerativeModel("models/gemini-pro")
    chat = model.start_chat()
    response = chat.send_message("Hello Gemini! Are you working?")
    print(" Gemini Response:\n", response.text)
except Exception as e:
    print(" Error communicating with Gemini:\n", e)
