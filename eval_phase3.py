"""
AhkameSharyat v2 - Phase 3 retrieval test (eval_phase3.py)
============================================================
Chalane ka tareeqa:
    1. Is file ko C:\\AhkameShariyat-RAG folder mein copy karo
       (eval_v2.py wahi pehle se hai, ye usi ke sawal istemal karta hai).
    2. Wahan se chalao:  python eval_phase3.py
    3. Results results\\ folder mein eval_phase3_<date>.txt mein save honge.

Phase 3 kya hai aur ye file kya naapti hai:
    Masla ye pakra gaya tha ke kuch sawalon (rutubat, ghusl, qiraat adab)
    par sahi chunk kitab mein maujood hai, lekin embedding model use
    top 4 mein nahi lata. Phase 3 ka ilaaj retrieval ki tartib badalna hai:
      - Pehle top 20 chunks uthao (top 4 nahi).
      - Phir unhe dobara tartib do (rerank): jis chunk ke text mein
        sawal ke khaas fiqhi alfaaz maujood hon use thora boost do,
        aur jis chunk ka BAB sawal ke lafz se milta ho use boost do.
      - Aakhir mein top 4 lo.
    Ye file bilkul wahi rerank chala kar naapti hai ke Recall@4
    76.7% se barhta hai ya nahi, aur har sawal par dikhati hai ke sahi
    chunk rerank se pehle kis number par tha aur baad mein kahan gaya.
    Agar ye number yahan barhta hai, tabhi yehi logic asal backend
    mein lagegi. Pehle naap, phir tabdeeli.

Roman Urdu sawal is test mein jaan boojh kar waisay ke waisay hain:
    un ka ilaaj app ki translation layer hai jo backend mein lagegi,
    retrieval rerank unhe nahi bacha sakta. Un ke number alag ginay
    jate hain taake Urdu wala asal score saaf dikhe.
"""

import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eval_v2 import QUESTIONS, is_correct, normalize  # noqa: E402

RAG_FOLDER = os.environ.get("AHKAME_RAG_FOLDER", r"C:\AhkameShariyat-RAG")
DB_FOLDER = os.path.join(RAG_FOLDER, "vector_db")
RESULTS_FOLDER = os.path.join(RAG_FOLDER, "results")
COLLECTION_NAME = "bahar_e_shariat_v2"
MODEL_NAME = "intfloat/multilingual-e5-base"

FETCH_K = 20            # pehle itne chunks uthao
KEYWORD_BOOST = 0.008   # har alag khaas lafz ke milne par
KEYWORD_CAP = 4         # ziyada se ziyada itne alfaaz ginay jayenge
BAB_BOOST = 0.025       # bab ka lafz sawal mein mile to

# Sawal ke aam alfaaz, jin ka milna koi khaas baat nahi
STOPWORDS = {
    "کیا", "ہے", "ہیں", "ہو", "تو", "کا", "کی", "کے", "کن", "کب",
    "کیسے", "والا", "والی", "والے", "سے", "میں", "پر", "اور", "بھی",
    "نے", "اس", "جو", "اگر", "جائے", "جاتا", "جاتی", "چاہیے", "کتنی",
    "کتنا", "کون", "کس", "ہوتا", "ہوتی", "ہوئے", "کر", "دن",
}

lines = []


def log(text=""):
    print(text)
    lines.append(text)


def question_terms(question):
    """Sawal se khaas alfaaz nikalo (aam alfaaz hata kar), saaf shakal mein."""
    terms = []
    for word in question.replace("؟", " ").split():
        w = normalize(word)
        raw = word.strip("؟?۔")
        if len(raw) >= 3 and raw not in STOPWORDS and w and w not in terms:
            terms.append(w)
    return terms


def rerank(candidates, terms):
    """
    candidates: list of dicts {doc, meta, distance}
    Har candidate ka naya score = distance - boost.
    Boost: text mein mile har alag khaas lafz par KEYWORD_BOOST (cap tak),
    aur bab mein lafz mile to BAB_BOOST. Score jitna kam, utna behtar.
    """
    scored = []
    for cand in candidates:
        text_norm = normalize(cand["doc"])
        bab_norm = normalize(cand["meta"].get("bab", "") or "")
        hits = sum(1 for t in terms if t in text_norm)
        boost = min(hits, KEYWORD_CAP) * KEYWORD_BOOST
        bab_hit = any(t in bab_norm for t in terms)
        if bab_hit:
            boost += BAB_BOOST
        scored.append({
            **cand,
            "hits": hits,
            "bab_hit": bab_hit,
            "boost": boost,
            "score": cand["distance"] - boost,
        })
    scored.sort(key=lambda c: c["score"])
    return scored


def first_correct_rank(ranked, exp_bab, exp_start, exp_end):
    for rank, cand in enumerate(ranked, 1):
        if is_correct(cand["meta"], exp_bab, exp_start, exp_end, bab_check=True):
            return rank
    return None


def main():
    import chromadb
    from sentence_transformers import SentenceTransformer

    started = datetime.now()
    log("AhkameSharyat v2 - Phase 3 retrieval test")
    log("Run at: %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    log("Collection: %s | Fetch top %d, rerank, phir top 4" % (COLLECTION_NAME, FETCH_K))
    log("Boosts: keyword %.3f/lafz (cap %d), bab %.3f" % (KEYWORD_BOOST, KEYWORD_CAP, BAB_BOOST))
    log("")

    log("Embedding model load kar rahe hain...")
    model = SentenceTransformer(MODEL_NAME)
    client = chromadb.PersistentClient(path=DB_FOLDER)
    collection = client.get_collection(name=COLLECTION_NAME)
    log("Collection mein chunks: %d" % collection.count())
    log("")

    stats = {"plain4": 0, "rerank4": 0, "rerank8": 0,
             "urdu_plain4": 0, "urdu_rerank4": 0, "urdu_total": 0}

    for idx, (question, exp_bab, exp_start, exp_end, topic, is_roman) in enumerate(QUESTIONS, 1):
        emb = model.encode(["query: " + question], show_progress_bar=False).tolist()
        res = collection.query(query_embeddings=emb, n_results=FETCH_K)
        cands = [{"doc": d, "meta": m, "distance": dist}
                 for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])]

        plain_rank = first_correct_rank(cands, exp_bab, exp_start, exp_end)
        terms = question_terms(question)
        ranked = rerank(cands, terms)
        new_rank = first_correct_rank(ranked, exp_bab, exp_start, exp_end)

        if plain_rank is not None and plain_rank <= 4:
            stats["plain4"] += 1
        if new_rank is not None and new_rank <= 4:
            stats["rerank4"] += 1
        if new_rank is not None and new_rank <= 8:
            stats["rerank8"] += 1
        if not is_roman:
            stats["urdu_total"] += 1
            if plain_rank is not None and plain_rank <= 4:
                stats["urdu_plain4"] += 1
            if new_rank is not None and new_rank <= 4:
                stats["urdu_rerank4"] += 1

        label = "Q%02d [%s]%s" % (idx, topic, " (Roman Urdu)" if is_roman else "")
        log("%s  pehle: %s | rerank ke baad: %s" % (
            label,
            ("rank %d" % plain_rank) if plain_rank else "top 20 mein bhi nahi",
            ("rank %d" % new_rank) if new_rank else "top 20 mein bhi nahi"))
        log("    Sawal: %s" % question)
        log("    Khaas alfaaz: %s" % ", ".join(terms))
        for rank, cand in enumerate(ranked[:4], 1):
            m = cand["meta"]
            log("    #%d  dist %.4f  boost %.3f (alfaaz %d, bab %s)  %s | %s | bab: %s"
                % (rank, cand["distance"], cand["boost"], cand["hits"],
                   "mila" if cand["bab_hit"] else "-",
                   m.get("volume", "?"), m.get("page_range", "?"),
                   m.get("bab", "") or "(koi bab nahi)"))
        log("")

    total = len(QUESTIONS)
    log("=== SUMMARY ===")
    log("Baghair rerank (jaisa eval_v2 tha): Recall@4 = %d/%d = %.1f%%"
        % (stats["plain4"], total, 100.0 * stats["plain4"] / total))
    log("Phase 3 rerank ke sath:            Recall@4 = %d/%d = %.1f%%"
        % (stats["rerank4"], total, 100.0 * stats["rerank4"] / total))
    log("Phase 3 rerank ke sath:            Recall@8 = %d/%d = %.1f%%"
        % (stats["rerank8"], total, 100.0 * stats["rerank8"] / total))
    log("Sirf Urdu script sawal: pehle @4 = %d/%d, rerank @4 = %d/%d"
        % (stats["urdu_plain4"], stats["urdu_total"],
           stats["urdu_rerank4"], stats["urdu_total"]))
    log("")
    log("DONE. Phase 3 test complete.")
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    out_path = os.path.join(
        RESULTS_FOLDER, "eval_phase3_%s.txt" % started.strftime("%Y%m%d_%H%M%S"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("")
    print("Results saved to: %s" % out_path)


if __name__ == "__main__":
    main()
