# AhkameSharyat

Bilingual (Urdu / English) Islamic Q&A assistant following Barelvi fiqh of Ala Hazrat Imam Ahmed Raza Khan, with retrieval over Bahar-e-Shariat. Ask in Urdu script, Roman Urdu, or English; answers come only from the book, with volume, page, and bab cited.

## What it does

- FastAPI backend (`backend.py`, the v2 retrieval pipeline) with a React frontend (black and gold UI, RTL in Urdu, quick questions in both languages, voice input).
- Retrieval: Bahar-e-Shariat embedded with `intfloat/multilingual-e5-base` in ChromaDB (collection `bahar_e_shariat_v2`), top 20 fetch, keyword merge, rerank with keyword and bab boosts, and a distance threshold that refuses rather than guessing.
- Answers: Groq `openai/gpt-oss-120b` (translation and fallback: `openai/gpt-oss-20b`), streaming over SSE, with sources sent first.

## Measured results (22 Nov 2026, 30-question benchmark)

| System | Recall@4 | Note |
| --- | --- | --- |
| v1 (old chunks, page-overlap check) | 76.7% | keyword benchmark baseline was 73.3% @4 |
| v2 chunks only | 76.7% | scored under the stricter bab + page check |
| v2 + Phase 3 rerank | **80.0%** | Urdu-script subset 23/25 |
| v2 backend selftest | 5/5 | incl. the rutubat question (page 307 chunk at rank 2) |

The two remaining benchmark misses are questions whose correct chunk falls outside the top 20 fetch; the backend's keyword merge addresses that class. Roman Urdu questions go through the translation layer in the live app; the offline benchmark tests retrieval without it by design.

## Setup

1. Copy `.env.example` to `.env` and set `GROQ_API_KEY`.
2. Backend: `pip install -r requirements.txt`, then `python backend.py serve` (port 8000).
3. Frontend: `cd ahkamesharyat && npm install && npm start` (Create React App; the app opens on port 3000).
4. Health check: `http://localhost:8000/health`.

## Repository layout

- `backend.py` - the live backend (v2 retrieval pipeline, translation, answers, SSE in the frontend's format). The original May 2026 backend remains in this repo's first commit.
- `ahkamesharyat/` - React frontend (Create React App, `src/App.js`).
- `build_v2.py`, `eval_v2.py`, `eval_phase3.py` - chunking + embedding, benchmark, and retrieval test scripts (run against the local data folder, which is not in this repo).
- `baseline_v2.py`, `extract_headings_sample.py` - diagnosis and heading sampling tools.

## What changed in v2 (Nov 2026)

- Chunks rebuilt with bab and kitab metadata (12,707 masla-sized chunks; 99.2% carry a bab, 94.9% a masla number).
- Embeddings carry the bab name as context; stored documents stay clean book text.
- Retrieval fetches top 20, merges keyword-matched chunks, reranks with keyword and bab boosts, and refuses when the best match is too far (distance above 0.20).
- Translation examples cover six topics instead of only wudu, and the app queries both the original and the translated question.
- The original answer model (Llama 3.3 70B) was retired by Groq in Aug 2026; the backend now uses the gpt-oss models with an automatic fallback, so a model failure no longer crashes the stream.

## Notes

- The Bahar-e-Shariat data and the vector database are not in this repo (see `.gitignore`); only the code and the build/eval scripts are pushed.
- Answers are generated from retrieved references only. Where no reference is found, the app says so instead of guessing. For a ruling, a qualified scholar remains the authority.

## Built by

Muhammad Ubaid Idrees - BS AI student, Dawood University of Engineering and Technology, Karachi
