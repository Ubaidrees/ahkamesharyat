"""
AhkameSharyat backend v7 - makroohat ke hawale alag hisse mein, darja bab se tay hoga
======================================================
Ye tumhari asal backend.py ki jagah lene ke liye hai, lekin pehle
sirf is ka selftest chalana hai (neeche dekho). Purani backend.py ko
abhi mat hatana.

Purani backend se farq (jo kuch naapa gaya tha, wahi badla hai):
  1. Collection: bahar_e_shariat_v2 (bab metadata wali).
  2. Retrieval: top 4 seedha nahi. Pehle top 20, phir keyword merge:
     sawal ke khaas alfaaz jin chunks ke text mein maujood hain woh
     bhi ummeedwar ban jate hain (yehi wo ilaaj hai jo rutubat jaise
     sawalon ke liye chahiye tha, jahan sahi chunk top 20 se bhi
     bahar reh gaya tha). Phir eval_phase3 wali rerank: keyword
     boost + bab boost. Aakhir mein top 5.
  3. Do queries chalti hain: asal sawal aur us ka Urdu tarjuma,
     dono ke ummeedwar mila kar rerank hote hain.
  4. Translation ke few-shot examples ab har mauzu se hain
     (wudu, roza, namaz, zakat, ghusl, talaq). Purane sirf wudu
     par thay, jo mauzu badal sakte thay.
  5. Distance threshold: sab se ache chunk ka distance bhi agar
     0.20 se ziyada ho to backend khud mana kar deta hai ke is
     sawal ka hawala nahi mila, is ki bajaye ke model andaze se
     jawab ghare. (Ye number naap kar rakha hai: sahi chunks ki
     ausat 0.143, ghalat top-1 ki 0.181 thi.)
  6. Sources mein ab bab ka naam bhi jata hai, aur har sawal ka
     pura retrieval record results folder mein log hota hai.

System prompts tumhare asal prompts ki rooh ke mutabiq dobara
likhe hain (hawale se hi jawab, mauzu na mile to inkar, hawala
saath mein). Agar tum chaho to apni purani backend.py ke prompts
yahan lafz-ba-lafz daal sakte ho, retrieval wali tabdeeli us se
alag hisse mein hai.

Chalana:
  Selftest (sirf retrieval, Groq key ki zaroorat nahi):
      python backend_v7.py selftest
  Asal server:
      python backend_v7.py serve
"""

import json
import os
import re
import sys
from datetime import datetime

# ---------------------------------------------------------------- config
RAG_FOLDER = os.environ.get("AHKAME_RAG_FOLDER", r"C:\AhkameShariyat-RAG")
DB_FOLDER = os.path.join(RAG_FOLDER, "vector_db")
RESULTS_FOLDER = os.path.join(RAG_FOLDER, "results")
COLLECTION_NAME = "bahar_e_shariat_v2"
MODEL_NAME = "intfloat/multilingual-e5-base"
# Groq ne llama-3.3-70b-versatile ko free/developer accounts ke liye
# 16 Aug 2026 ko band kar diya tha (isiliye purani backend bhi aaj
# 404 deti). Groq ka apna bataya hua successor gpt-oss-120b hai,
# tarjume ke liye usi khandan ka tez chhota model gpt-oss-20b.
ANSWER_MODEL = "openai/gpt-oss-120b"
TRANSLATE_MODEL = "openai/gpt-oss-20b"
FALLBACK_MODEL = "openai/gpt-oss-20b"

FETCH_K = 20
FINAL_K = 5
KEYWORD_BOOST = 0.008
KEYWORD_CAP = 4
BAB_BOOST = 0.025
REFUSAL_DISTANCE = 0.20
KEYWORD_MERGE_TERMS = 3     # itne khaas alfaaz par seedha text search
KEYWORD_MERGE_LIMIT = 10    # har lafz par itne chunks tak

STOPWORDS = {
    "کیا", "ہے", "ہیں", "ہو", "تو", "کا", "کی", "کے", "کن", "کب",
    "کیسے", "والا", "والی", "والے", "سے", "میں", "پر", "اور", "بھی",
    "نے", "اس", "جو", "اگر", "جائے", "جاتا", "جاتی", "چاہیے", "کتنی",
    "کتنا", "کون", "کس", "ہوتا", "ہوتی", "ہوئے", "کر", "دن",
}

DIACRITICS = re.compile(r"[ً-ٰٟـ]")
CHAR_MAP = str.maketrans({
    "ۃ": "ة",  # ۃ -> ة
    "ی": "ي",  # ی -> ي
    "ک": "ك",  # ک -> ك
    "ھ": "ه",  # ھ -> ه
})


def normalize(text):
    """eval_v2 wali hi safai, taake dono jagah matching ek jaisi ho."""
    if not text:
        return ""
    text = text.translate(CHAR_MAP)
    text = DIACRITICS.sub("", text)
    return re.sub(r"\s+", "", text)


def question_terms(question):
    terms = []
    for word in question.replace("؟", " ").split():
        raw = word.strip("؟?۔")
        w = normalize(raw)
        if len(raw) >= 3 and raw not in STOPWORDS and w and w not in terms:
            terms.append((raw, w))
    return terms


# ---------------------------------------------------------------- translation
TRANSLATE_SYSTEM = (
    "You translate a user's Islamic question into Urdu script for searching "
    "a fiqh book. Translate ONLY, word by word in meaning. Do NOT change the "
    "topic, do NOT substitute a related concept, do NOT add or remove "
    "anything. If the input is already in Urdu script, return it unchanged. "
    "Reply with the translation only, nothing else."
)

TRANSLATE_EXAMPLES = [
    ("wuzu kab toot jata hai?", "وضو کب ٹوٹ جاتا ہے؟"),
    ("roza kin cheezon se toot jata hai?", "روزہ کن چیزوں سے ٹوٹ جاتا ہے؟"),
    ("ghusl kab farz hota hai?", "غسل کب فرض ہوتا ہے؟"),
    ("zakat kis par farz hai?", "زکاۃ کس پر فرض ہے؟"),
    ("talaq ka kaffara kya hai?", "طلاق کا کفارہ کیا ہے؟"),
    ("fajr ki namaz ka waqt kya hai?", "فجر کی نماز کا وقت کیا ہے؟"),
    ("hi", "سلام"),
]


def translate_for_search(groq_client, message):
    """Roman Urdu / English sawal ko Urdu script mein badlo (search ke liye)."""
    messages = [{"role": "system", "content": TRANSLATE_SYSTEM}]
    for src, dst in TRANSLATE_EXAMPLES:
        messages.append({"role": "user", "content": src})
        messages.append({"role": "assistant", "content": dst})
    messages.append({"role": "user", "content": message})
    for model_name in (TRANSLATE_MODEL, ANSWER_MODEL):
        try:
            resp = groq_client.chat.completions.create(
                model=model_name, messages=messages, temperature=0,
                max_tokens=300)
            out = (resp.choices[0].message.content or "").strip()
            if out and len(out) <= 300:
                return out
        except Exception:
            continue
    return message


# ---------------------------------------------------------------- retrieval
class Retriever:
    def __init__(self):
        import chromadb
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(MODEL_NAME)
        client = chromadb.PersistentClient(path=DB_FOLDER)
        self.collection = client.get_collection(name=COLLECTION_NAME)

    def embed(self, text):
        return self.model.encode(["query: " + text],
                                 show_progress_bar=False).tolist()[0]

    def _fetch(self, query_text, n):
        emb = self.embed(query_text)
        res = self.collection.query(query_embeddings=[emb], n_results=n)
        out = []
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0],
                                   res["distances"][0]):
            out.append({"doc": doc, "meta": meta, "distance": float(dist)})
        return out, emb

    def _keyword_merge(self, query_text, query_emb, seen_ids):
        """Sawal ke khaas alfaaz wale chunks seedha text search se lao,
        un ka distance query embedding se khud hisaab karke."""
        import numpy as np
        terms = question_terms(query_text)
        terms = sorted(terms, key=lambda t: -len(t[0]))[:KEYWORD_MERGE_TERMS]
        merged = []
        q = np.array(query_emb, dtype=float)
        q = q / (np.linalg.norm(q) or 1.0)
        for raw_term, _ in terms:
            try:
                got = self.collection.get(
                    where_document={"$contains": raw_term},
                    include=["documents", "metadatas", "embeddings"],
                    limit=KEYWORD_MERGE_LIMIT)
            except Exception:
                continue
            for doc, meta, emb in zip(got["documents"], got["metadatas"],
                                      got["embeddings"]):
                cid = "%s|%s" % (meta.get("volume"), meta.get("page_range"))
                if cid in seen_ids:
                    continue
                seen_ids.add(cid)
                e = np.array(emb, dtype=float)
                e = e / (np.linalg.norm(e) or 1.0)
                dist = float(1.0 - np.dot(q, e))
                merged.append({"doc": doc, "meta": meta, "distance": dist,
                               "via_keyword": raw_term})
        return merged

    def rerank(self, candidates, terms_norm):
        scored = []
        for cand in candidates:
            text_norm = normalize(cand["doc"])
            bab_norm = normalize(cand["meta"].get("bab", "") or "")
            hits = sum(1 for t in terms_norm if t in text_norm)
            boost = min(hits, KEYWORD_CAP) * KEYWORD_BOOST
            if any(t in bab_norm for t in terms_norm):
                boost += BAB_BOOST
            scored.append({**cand, "boost": boost,
                           "score": cand["distance"] - boost})
        scored.sort(key=lambda c: c["score"])
        return scored

    def retrieve(self, original_query, search_query):
        """Returns (top_chunks, refused_bool). Do queries mila kar,
        keyword merge, phir rerank, phir threshold check."""
        candidates, _ = self._fetch(search_query, FETCH_K)
        seen = {"%s|%s" % (c["meta"].get("volume"), c["meta"].get("page_range"))
                for c in candidates}
        if normalize(original_query) != normalize(search_query):
            more, _ = self._fetch(original_query, FETCH_K)
            for c in more:
                cid = "%s|%s" % (c["meta"].get("volume"),
                                 c["meta"].get("page_range"))
                if cid not in seen:
                    seen.add(cid)
                    candidates.append(c)
        _, emb = self._fetch(search_query, 1)
        candidates.extend(self._keyword_merge(search_query, emb, seen))

        terms_norm = [w for _, w in question_terms(search_query)]
        ranked = self.rerank(candidates, terms_norm)
        top = ranked[:FINAL_K]
        refused = not top or top[0]["distance"] > REFUSAL_DISTANCE
        return top, refused


def log_qa(question, search_query, top, refused):
    try:
        os.makedirs(RESULTS_FOLDER, exist_ok=True)
        path = os.path.join(
            RESULTS_FOLDER,
            "qa_log_%s.txt" % datetime.now().strftime("%Y%m%d"))
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n--- %s\nSawal: %s\nSearch query: %s\nRefused: %s\n"
                    % (datetime.now().strftime("%H:%M:%S"), question,
                       search_query, refused))
            for i, c in enumerate(top, 1):
                m = c["meta"]
                f.write("  #%d dist %.4f boost %.3f %s | %s | bab: %s\n"
                        % (i, c["distance"], c.get("boost", 0),
                           m.get("volume"), m.get("page_range"),
                           m.get("bab", "")))
    except Exception:
        pass


# ---------------------------------------------------------------- answer prompts
SYSTEM_URDU = (
    "تم ایک اسلامی سوال و جواب کے معاون ہو جو بہارِ شریعت (فقہِ حنفی، بریلوی مکتبِ فکر، "
    "اعلیٰ حضرت امام احمد رضا خان کی روایت) کی بنیاد پر جواب دیتا ہے۔ نیچے دیے گئے حوالہ جات "
    "ہی تمہارا واحد ماخذ ہیں۔ قواعد: (1) جواب صرف انہی حوالہ جات کی بنیاد پر دو، اپنی طرف سے "
    "کوئی حکم نہ گھڑو۔ (2) اگر حوالہ جات اس سوال کا جواب نہیں دیتے تو صاف کہہ دو کہ اس سوال "
    "کا حوالہ بہارِ شریعت میں نہیں مل سکا۔ (3) جواب کے آخر میں ماخذ لکھو: جلد، صفحہ اور باب۔ "
    "(4) جواب اردو رسم الخط میں، سادہ اور واضح زبان میں دو۔ "
    "(5) درجہ بندی کا فرق ہر حال میں برقرار رکھو: جو عمل حوالے میں مکروہ لکھا ہے اسے "
    "حرام، ناجائز یا توڑنے والا ہرگز نہ کہو۔ جو چیزیں روزہ، وضو یا نماز کو توڑتی یا "
    "فاسد کرتی ہیں انہیں الگ لکھو، اور مکروہات کو الگ عنوان کے تحت لکھو، دونوں کو "
    "ایک فہرست میں کبھی نہ ملاو۔ کسی عمل کا درجہ اس کے باب سے طے ہوگا: جو عمل "
    "مکروہات کے باب سے آیا ہے وہ مکروہات ہی میں لکھا جائے گا، چاہے اس کے متن میں "
    "باطل یا حرام جیسے سخت الفاظ آئے ہوں، کیونکہ کتاب نے خود اسے مکروہات کے باب "
    "میں رکھا ہے۔ (6) ہر حکم وہی درجہ لے کر لکھو جو کتاب میں ہے: "
    "فرض، واجب، سنت، مستحب، مکروہ یا حرام، جو لفظ حوالے میں ہے وہی استعمال کرو۔ "
    "(7) جواب ہمیشہ سادے متن میں دو: جدول (ٹیبل) ہرگز نہ بناو، | والا نشان اور ** "
    "والے ستارے بالکل استعمال نہ کرو۔ ہر نکتہ الگ سطر میں لکھو، عنوان الگ سطر میں "
    "لکھو، اور فہرست کے لیے سادہ نمبر (1، 2، 3) یا • کا نشان استعمال کرو۔"
)

SYSTEM_ENGLISH = (
    "You are an Islamic Q&A assistant answering from Bahar-e-Shariat (Hanafi fiqh, "
    "Barelvi tradition of Ala Hazrat Imam Ahmed Raza Khan). The references provided "
    "below are your ONLY source. Rules: (1) Answer strictly from those references, "
    "never invent a ruling. (2) If the references do not answer the question, say "
    "clearly that the reference could not be found in Bahar-e-Shariat. (3) End with "
    "the source: volume, page and chapter (bab). (4) Answer in clear, simple English. "
    "(5) Always preserve the legal grade exactly as the reference states it: if an act "
    "is called makruh in the reference, never call it haram or something that breaks "
    "the fast, wudu or prayer. List breakers separately from makruhat, under separate "
    "headings, never in one mixed list. An act's category is decided by its "
    "chapter: anything taken from a makruhat chapter is written under makruhat, "
    "even if its text uses strong words like void or haram, because the book "
    "itself placed it in the makruhat chapter. (6) Use the reference's own grading words: "
    "fard, wajib, sunnah, mustahab, makruh, haram. "
    "(7) Always answer in plain text: never create tables, never use the | symbol "
    "or ** asterisks or any markdown formatting. Put each point on its own line, "
    "headings on their own line, and use simple numbers (1, 2, 3) or the bullet "
    "character for lists."
)

REFUSAL_URDU = (
    "معذرت، اس سوال کا متعلقہ حوالہ بہارِ شریعت میں تلاش کے باوجود نہیں مل سکا، "
    "اس لیے میں اندازے سے جواب نہیں دے سکتا۔ سوال کو ذرا مختلف الفاظ میں لکھ کر "
    "دوبارہ کوشش کریں، یا کسی مستند عالم سے رجوع فرمائیں۔"
)
REFUSAL_ENGLISH = (
    "Sorry, I could not find a relevant reference for this question in "
    "Bahar-e-Shariat, so I cannot answer from guesswork. Please try "
    "rephrasing the question, or consult a qualified scholar."
)

# ---------------------------------------------------------------- v8: safety
# Hassas mauzuaat: in abwab ke sawalon par AI ka khulasa NAHI banta,
# sirf kitab ki asal عبارات dikhayi jati hain aur mufti se rujoo ki
# hidayat di jati hai. Pehchan chunk ke bab se hoti hai jo metadata
# mein pehle se maujood hai.
HIGH_STAKES_PATTERNS = [normalize(p) for p in (
    "طلاق", "رجعت", "خلع", "ظہار", "ایلا", "لعان", "عدت",
    "نکاح", "محرمات", "مہر",
    "میراث", "فرائض", "عصبات", "وصیت",
    "قسم", "کفر", "حدود",
)]


def is_high_stakes(bab):
    nb = normalize(bab or "")
    return any(p in nb for p in HIGH_STAKES_PATTERNS)


NOTICE_URDU = (
    "یہ ایک حساس موضوع ہے، اس لیے یہاں اے آئی کا خلاصہ نہیں دیا جا رہا۔ "
    "اوپر بہارِ شریعت کی اصل عبارات دکھا دی گئی ہیں۔ اپنے معاملے کے لیے "
    "کسی مستند مفتی صاحب سے رجوع فرمائیں۔"
)
NOTICE_ENGLISH = (
    "This is a sensitive topic, so no AI summary is given here. The "
    "original passages from Bahar-e-Shariat are shown above. For your "
    "own situation, please consult a qualified mufti."
)


# ---------------------------------------------------------------- app
def build_app():
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import StreamingResponse
    from pydantic import BaseModel

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
    from groq import Groq

    app = FastAPI(title="AhkameSharyat v2")
    app.add_middleware(CORSMiddleware, allow_origins=["*"],
                       allow_methods=["*"], allow_headers=["*"])
    retriever = Retriever()
    groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

    class ChatIn(BaseModel):
        message: str
        language: str = "urdu"
        history: list = []

    @app.get("/health")
    def health():
        return {"status": "ok", "collection": COLLECTION_NAME}

    @app.post("/chat")
    def chat(body: ChatIn):
        message = (body.message or "").strip()
        if not message:
            return {"error": "empty message"}
        urdu_mode = (body.language or "urdu").lower().startswith("ur")
        search_query = translate_for_search(groq_client, message)
        top, refused = retriever.retrieve(message, search_query)
        log_qa(message, search_query, top, refused)

        sources = [{
            "volume": c["meta"].get("volume", ""),
            "page_range": c["meta"].get("page_range", ""),
            "bab": c["meta"].get("bab", ""),
            "text": c["doc"],
        } for c in top]
        mode = "answer"
        if not refused and any(is_high_stakes(s["bab"]) for s in sources):
            mode = "passages_only"

        def stream():
            yield "data: %s\n\n" % json.dumps(
                {"type": "sources", "sources": sources,
                 "refused": refused, "mode": mode})
            if refused:
                text = REFUSAL_URDU if urdu_mode else REFUSAL_ENGLISH
                yield "data: %s\n\n" % json.dumps({"type": "text", "content": text})
                yield "data: %s\n\n" % json.dumps({"type": "done"})
                return
            if mode == "passages_only":
                note = NOTICE_URDU if urdu_mode else NOTICE_ENGLISH
                yield "data: %s\n\n" % json.dumps({"type": "text", "content": note})
                yield "data: %s\n\n" % json.dumps({"type": "done"})
                return
            def fmt_ref(i, s, c):
                return "[حوالہ %d، %s، صفحہ %s، باب: %s]\n%s" % (
                    i, s["volume"], s["page_range"], s["bab"], c["doc"])
            normal = [(s, c) for s, c in zip(sources, top)
                      if "مکروہات" not in (s["bab"] or "")]
            makrooh = [(s, c) for s, c in zip(sources, top)
                       if "مکروہات" in (s["bab"] or "")]
            parts = []
            n = 0
            for s, c in normal:
                n += 1
                parts.append(fmt_ref(n, s, c))
            if makrooh:
                parts.append("ذیل کے حوالے مکروہات کے ابواب سے ہیں۔ ان میں مذکور "
                             "اعمال صرف مکروہات کے عنوان کے تحت لکھنے ہیں:")
                for s, c in makrooh:
                    n += 1
                    parts.append(fmt_ref(n, s, c))
            context = "\n\n".join(parts)
            system = SYSTEM_URDU if urdu_mode else SYSTEM_ENGLISH
            msgs = [{"role": "system",
                     "content": system + "\n\nحوالہ جات:\n" + context}]
            for h in (body.history or [])[-5:]:
                if isinstance(h, dict) and h.get("role"):
                    htext = h.get("content") or h.get("text") or ""
                    hrole = "assistant" if h["role"] in ("bot", "assistant") else "user"
                    if htext:
                        msgs.append({"role": hrole, "content": htext})
            msgs.append({"role": "user", "content": message})
            # Model gir jaye to stream crash nahi hoga: pehle bara
            # model, phir chhota, phir shayistagi se error ka jawab.
            answered = False
            for model_name in (ANSWER_MODEL, FALLBACK_MODEL):
                try:
                    resp = groq_client.chat.completions.create(
                        model=model_name, messages=msgs, temperature=0,
                        max_tokens=4096, stream=True)
                    for chunk in resp:
                        delta = chunk.choices[0].delta.content or ""
                        if delta:
                            answered = True
                            yield "data: %s\n\n" % json.dumps(
                                {"type": "text", "content": delta})
                    break
                except Exception:
                    if answered:
                        break
                    continue
            if not answered:
                err = ("معذرت، اس وقت جواب بنانے میں فنی مسئلہ آ رہا ہے۔ "
                       "کچھ دیر بعد دوبارہ کوشش کریں۔") if urdu_mode else (
                       "Sorry, there is a technical problem generating the "
                       "answer right now. Please try again shortly.")
                yield "data: %s\n\n" % json.dumps({"type": "text", "content": err})
            yield "data: %s\n\n" % json.dumps({"type": "done"})

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app


# ---------------------------------------------------------------- selftest
SELFTEST_QUESTIONS = [
    "عورت کی شرمگاہ سے رطوبت نکلے تو کیا وضو ٹوٹ جاتا ہے؟",   # Q02: keyword merge ka imtihan
    "قرآن مجید پڑھنے کے آداب کیا ہیں؟",                        # Q13: doosra mushkil sawal
    "غسل کب فرض ہوتا ہے اور اس کا طریقہ کیا ہے؟",              # Q03: rerank ne bachaya tha
    "نفاس کی مدت کتنی ہے؟",                                    # aasan sawal, rank 1 rehna chahiye
    "وتر کی نماز کتنی رکعت ہے؟",                               # aasan sawal
]


def selftest():
    print("Backend v2 selftest: sirf retrieval (Groq ki zaroorat nahi)")
    print("Collection: %s" % COLLECTION_NAME)
    retriever = Retriever()
    print("Retriever ready. %d sawal test ho rahe hain...\n" % len(SELFTEST_QUESTIONS))
    for q in SELFTEST_QUESTIONS:
        top, refused = retriever.retrieve(q, q)
        print("Sawal: %s" % q)
        print("  Refused (threshold): %s" % refused)
        for i, c in enumerate(top, 1):
            m = c["meta"]
            print("  #%d dist %.4f boost %.3f%s  %s | %s | bab: %s"
                  % (i, c["distance"], c.get("boost", 0),
                     " | keyword se aya" if c.get("via_keyword") else "",
                     m.get("volume"), m.get("page_range"), m.get("bab", "")))
        print("")
    print("DONE. Agar pehle sawal (rutubat) mein Jild 1, page 307 ke")
    print("aas paas ka chunk top 5 mein hai to keyword merge kaam kar raha hai.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        selftest()
    elif len(sys.argv) > 1 and sys.argv[1] == "serve":
        import uvicorn
        print("=" * 60)
        print("BACKEND V8 chal raha hai (ye line purani file mein nahi hai)")
        print("Answer model: %s | Translate model: %s" % (ANSWER_MODEL, TRANSLATE_MODEL))
        print("=" * 60)
        uvicorn.run(build_app(), host="127.0.0.1", port=8000)
    else:
        print("Server ke liye: python backend_v7.py serve")
        print("Selftest ke liye: python backend_v7.py selftest")
