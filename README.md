# AhkameSharyat

Bilingual (Urdu / English) Islamic Q&A assistant following Barelvi fiqh of Ala Hazrat Imam Ahmed Raza Khan, with retrieval over Bahar-e-Shariat. Ask in Urdu script, Roman Urdu, or English; answers come only from the book, with volume, page, and bab cited.

Sawal Urdu, Roman Urdu ya English mein poochho. Jawab sirf Bahar-e-Shariat se, volume, page aur bab ke citation ke saath. Citation na mile to system mana kar deta hai, guess nahi karta.

Recall@4 86.9% on an 84-question verified benchmark (details below).

## What it does

- FastAPI backend (`backend.py`, current version v7: bab-split context so makroohat are never listed as breakers, plain-text answers, bab names in the source chips) with a React frontend (black and gold UI, RTL in Urdu, quick questions in both languages, voice input).
- Retrieval: Bahar-e-Shariat embedded with `intfloat/multilingual-e5-base` in ChromaDB (collection `bahar_e_shariat_v2`), top 20 fetch, keyword merge, rerank with keyword and bab boosts, and a distance threshold that refuses rather than guessing.
- Answers: Groq `openai/gpt-oss-120b` (translation and fallback: `openai/gpt-oss-20b`), streaming over SSE, with sources sent first.

## Measured results (27 Nov 2026, 84-question benchmark)

The benchmark covers all three volumes and nearly every major chapter, with the correct chapter and page verified for each question. The full question set and scoring rule are published in `benchmark_questions.csv` and `BENCHMARK.md`, so the numbers can be checked, not just believed.

| Measure | Result |
| --- | --- |
| Recall@4 (all 84 questions) | **86.9%** (73/84) |
| Recall@8 | 89.3% (75/84) |
| Recall@4, Urdu script subset (76 questions) | **94.7%** |
| Refusal simulation | 3 refusals, all on genuinely missed questions; on this benchmark, never a refusal of an answerable question |

Earlier milestones: the original v1 system scored 73.3% on a 15-topic keyword check and 76.7% under this stricter chapter + page check; bab-aware chunking plus reranking reached 80.0% on the first 30-question version of this benchmark.

## Limitations

- **Not 100%.** Two genuine Urdu misses are known: rajat (general divorce passages crowd out the specific chapter) and ghasb (the word for snatching misleads the keyword merge toward the chapter on sneezing, which shares its opening letters).
- **Roman Urdu** questions depend on the translation step; measured without it, as the offline benchmark does, they score far lower than in the live app.
- **Run variance.** The answer is complete when the needed passages reach the top 5; occasionally a relevant section is retrieved lower and the answer is shorter, though not wrong.
- **Local only.** The app is not deployed yet; a deployment pack exists but no public instance is running.
- **Data not included.** The book text and vector database are not in this repo, so a clone cannot run the full system without rebuilding the data pipeline (the build scripts are included).
- **Free-tier model dependence.** The answer model is a hosted free-tier LLM; when Groq retired the original model in Aug 2026, the backend had to migrate (it now falls back automatically).
- A reranking improvement aimed at the known misses is under experiment; results will replace the numbers above only when measured on this same benchmark, and a frozen held-out question set (never used for tuning) will be run once at the end as an untouched check.

## Setup

1. Copy `.env.example` to `.env` and set `GROQ_API_KEY`.
2. Backend: `pip install -r requirements.txt`, then `python backend.py serve` (port 8000).
3. Frontend: `cd ahkamesharyat && npm install && npm start` (Create React App; the app opens on port 3000).
4. Health check: `http://localhost:8000/health`.

## Repository layout

- `backend.py` - the live backend (v2 retrieval pipeline, translation, answers, SSE in the frontend's format). The original May 2026 backend remains in this repo's first commit.
- `ahkamesharyat/` - React frontend (Create React App, `src/App.js`).
- `benchmark_questions.csv`, `BENCHMARK.md` - the 84 benchmark questions with verified ground truth, and how they are scored.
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
