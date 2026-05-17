# 🕌 AhkameSharyat — Islamic Q&A Assistant

A bilingual AI-powered Islamic Q&A application that answers questions according to Ahkam e Sharyat, following Barelvi fiqh based on the teachings of Ala Hazrat Ahmed Raza Khan.

## Features
- 🤖 AI-powered Islamic Q&A using Groq API
- 🌐 Bilingual support — Urdu and English
- 📖 Answers based on Barelvi fiqh
- ⚡ Quick question suggestions
- 🎨 Beautiful black and gold Islamic themed UI
- 📱 RTL support for Urdu

## Tech Stack
- Frontend: React
- Backend: FastAPI (Python)
- AI: Groq API (Llama 3.3 70B)

## Setup

### Backend
Install dependencies:
pip install fastapi uvicorn groq python-dotenv

Add your Groq API key to .env file:
GROQ_API_KEY=your_api_key_here

Run backend:
uvicorn backend:app --reload

### Frontend
Install dependencies:
npm install

Run frontend:
npm start

Open http://localhost:3000 in your browser.

## Disclaimer
This app provides general Islamic information based on Barelvi fiqh.
Always verify rulings with a qualified Islamic scholar.

## Future Plans
- RAG integration with Bahar-e-Shariat (the authentic Sunni fiqh book)
- Answers will be cited directly from the book
- More authentic and trustworthy responses

## Built by
Muhammad Ubaid Idrees — BS AI Student
Dawood University of Engineering & Technology, Karachi