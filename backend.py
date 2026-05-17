from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from groq import Groq
from dotenv import load_dotenv
import os

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

class ChatRequest(BaseModel):
    message: str
    language: str

@app.post("/chat")
async def chat(request: ChatRequest):
    if request.language == "ur":
        system_prompt = "آپ ایک اسلامی عالم ہیں جو احکامِ شریعت کے مطابق جواب دیتے ہیں۔ آپ کے جوابات بریلوی فقہ کے مطابق ہوں۔ ہمیشہ اردو میں جواب دیں۔ جواب کے آخر میں لکھیں: 'تصدیق کے لیے کسی عالم سے رابطہ کریں۔'"
    else:
        system_prompt = "You are an Islamic scholar who answers according to Ahkam e Sharyat. Your answers follow Barelvi fiqh based on the teachings of Ala Hazrat Ahmed Raza Khan. Always end with: 'Please verify with a qualified scholar.'"

    result = client.chat.completions.create(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": request.message}
        ],
        model="llama-3.3-70b-versatile",
    )

    return {"response": result.choices[0].message.content}