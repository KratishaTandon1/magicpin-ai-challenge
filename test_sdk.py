import os
from google import genai
from google.genai import types

os.environ["GEMINI_API_KEY"] = "AIzaSyBr_4KXIIRInEbVleYhg81iFv6zD-CHNxE"
client = genai.Client()
try:
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents='hello'
    )
    print("Success SDK:", response.text)
except Exception as e:
    print("Failed SDK:", e)
