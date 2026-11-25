"""
AhkameSharyat v2 - Phase 4 benchmark (eval_v2.py)
==================================================
Chalane ka tareeqa (baseline wali tarah):
    1. Is file ko C:\\AhkameShariyat-RAG folder mein copy karo.
    2. Wahan se chalao:  python eval_v2.py
       (Kisi aur collection par chalana ho, maslan v1 se muqabla:)
                          python eval_v2.py bahar_e_shariat
    3. Results screen par bhi dikhenge aur C:\\AhkameShariyat-RAG\\results\\
       mein eval_v2_<date>.txt file mein save bhi ho jayenge.

Kya naapta hai:
    - 30 sawal, har ek ke sath ground truth: matlooba BAB aur page range.
      Page ranges headings sample se li gayi hain (har bab ki shuruaat
      wali page se agle bab ki shuruaat se pehle wali page tak).
    - Sawal SAHI tab mana jata hai jab retrieved chunk ka BAB matlooba
      bab ho AUR us ki page range matlooba range se overlap kare, aur
      chunk ka text print hota hai taake insan khud verify kar sake.
    - Recall@4 (asal app jo istemal karta hai) aur Recall@8 alag alag,
      plus sahi aur ghalat chunks ki ausat distance.
    - Aakhir mein 2 keyword-check sawal (talaq, qurbani) alag se, kyun
      ke un ke bab/page ground truth abhi maloom nahi; ye v1 batch
      test jaisi kamzor kasauti hai aur Recall mein shamil NAHI hoti.
    - 5 Roman Urdu sawal bhi hain, lekin sirf retrieval level par
      (translation step ke baghair), is liye un par nishan lagaya
      gaya hai.

V1 baseline se muqabla: v1 ka 73.3% HIT@4 ek AASAN keyword benchmark
par tha (sahi lafz milna hi kaafi tha). Ye benchmark sakht hai
(bab + page overlap), is liye is ka number v1 ke number se seedha
muqabla nahi karta. Asli muqabla: isi script ko v1 collection par
chala kar dekho (bab check v1 par skip ho jata hai, kyun ke v1 ke
chunks mein bab metadata hai hi nahi, aur ye report mein likha jata hai).
"""

import os
import re
import sys
from datetime import datetime

RAG_FOLDER = sys.argv[2] if len(sys.argv) > 2 else r"C:\AhkameShariyat-RAG"
COLLECTION_NAME = sys.argv[1] if len(sys.argv) > 1 else "bahar_e_shariat_v2"
DB_FOLDER = os.path.join(RAG_FOLDER, "vector_db")
RESULTS_FOLDER = os.path.join(RAG_FOLDER, "results")
MODEL_NAME = "intfloat/multilingual-e5-base"
TOP_K = 8

# ---------------------------------------------------------------- ground truth
# Har sawal: (sawal, matlooba bab ka hissa, page_start, page_end, topic, roman?)
# Page ranges: headings sample ke mutabiq, bab ki shuruaat se agle bab se
# pehle tak. Roza makruhaat ki aakhri page sample mein nahi thi, is liye
# us ki range pehle 10 pages tak rakhi gayi hai.
QUESTIONS = [
    ("وضو کے فرائض کیا ہیں؟", "وضو کا بیان", 287, 305, "wudu", False),
    ("عورت کی شرمگاہ سے رطوبت نکلے تو کیا وضو ٹوٹ جاتا ہے؟", "وضو توڑنے والی چیزوں کا بیان", 306, 313, "wudu", False),
    ("غسل کب فرض ہوتا ہے اور اس کا طریقہ کیا ہے؟", "غسل کا بیان", 314, 330, "ghusl", False),
    ("کون سا پانی پاک ہے اور کون سا ناپاک؟", "پانی کا بیان", 331, 337, "tahara", False),
    ("تیمم کب جائز ہے اور اس کا طریقہ کیا ہے؟", "تیمم کا بیان", 347, 364, "tayammum", False),
    ("حیض کی حالت میں نماز کا کیا حکم ہے؟", "حیض کا بیان", 372, 379, "haiz", False),
    ("نفاس کی مدت کتنی ہے؟", "نفاس کا بیان", 380, 386, "nifas", False),
    ("استحاضہ والی عورت نماز کیسے پڑھے؟", "استحاضہ کا بیان", 387, 390, "istihaza", False),
    ("نجاست پاک کرنے کا طریقہ کیا ہے؟", "نجاستوں کا بیان", 391, 407, "najasat", False),
    ("نماز کی شرطیں کیا ہیں؟", "نماز کی شرطوں کا بیان", 479, 545, "namaz", False),
    ("فجر کی نماز کا وقت کب سے کب تک ہے؟", "نماز کے وقتوں کا بیان", 448, 460, "namaz", False),
    ("اذان کا جواب دینے کا کیا حکم ہے؟", "اذان کا بیان", 461, 478, "azan", False),
    ("قرآن مجید پڑھنے کے آداب کیا ہیں؟", "قرآن مجید پڑھنے کا بیان", 546, 557, "qiraat", False),
    ("قراءت میں غلطی ہو جائے تو نماز کا کیا حکم ہے؟", "قراءت میں غلطی", 558, 561, "qiraat", False),
    ("امامت کی شرائط کیا ہیں؟", "امامت کا بیان", 562, 577, "imamat", False),
    ("جماعت سے نماز پڑھنے کا کیا ثواب ہے؟", "جماعت کا بیان", 578, 598, "jamaat", False),
    ("وتر کی نماز کتنی رکعت ہے؟", "وتر کا بیان", 657, 662, "witr", False),
    ("تراویح کی نماز کتنی رکعت ہے؟", "تراویح کا بیان", 693, 703, "taraweeh", False),
    ("قضا نماز کیسے پڑھی جائے؟", "قضا نماز کا بیان", 704, 712, "qaza", False),
    ("جمعہ کی نماز کا کیا حکم ہے؟", "جمعہ کا بیان", 757, 781, "jummah", False),
    ("عید کی نماز کا طریقہ کیا ہے؟", "عیدین کا بیان", 782, 790, "eid", False),
    ("روزے کی نیت کب کرنی چاہیے؟", "روزہ کا بیان", 963, 985, "roza", False),
    ("روزہ کن چیزوں سے ٹوٹ جاتا ہے؟", "روزہ توڑنے والی چیزوں کا بیان", 991, 1000, "roza", False),
    ("روزے کے مکروہات کیا ہیں؟", "روزہ کے مکروہات کا بیان", 1001, 1010, "roza", False),
    ("زکاۃ کس پر فرض ہے اور نصاب کتنا ہے؟", "زکاۃ", 871, 962, "zakat", False),
    ("wuzu kab toot jata hai?", "وضو توڑنے والی چیزوں کا بیان", 306, 313, "wudu", True),
    ("roza kin cheezon se toot jata hai?", "روزہ توڑنے والی چیزوں کا بیان", 991, 1000, "roza", True),
    ("ghusl kab farz hota hai?", "غسل کا بیان", 314, 330, "ghusl", True),
    ("tayammum kab jaiz hai?", "تیمم کا بیان", 347, 364, "tayammum", True),
    ("fajr ki namaz ka waqt kab se kab tak hai?", "نماز کے وقتوں کا بیان", 448, 460, "namaz", True),
]

# Keyword checks (kamzor kasauti, Recall mein shamil nahi):
KEYWORD_CHECKS = [
    ("طلاق کی کتنی قسمیں ہیں؟", "طلاق"),
    ("قربانی کس پر واجب ہے؟", "قربانی"),
]

lines = []


def log(text=""):
    print(text)
    lines.append(text)


# ---------------------------------------------------------------- helpers
DIACRITICS = re.compile(r"[\u064b-\u065f\u0670\u0640]")
# Urdu aur Arabic harf ki mukhtalif shaklein ek kar do, warna bab ka
# muqabla ek harf ki wajah se fail ho jata hai (maslan زکاۃ mein ة/ۃ).
CHAR_MAP = str.maketrans({
    "\u06c3": "\u0629",  # ۃ -> ة
    "\u06cc": "\u064a",  # ی -> ي
    "\u06a9": "\u0643",  # ک -> ك
    "\u06be": "\u0647",  # ھ -> ه
})


def normalize(text):
    """Zabar/zair/pesh aur tatweel hatao, harf ki shaklein ek karo,
    taake bab ka muqabla mazboot ho."""
    if not text:
        return ""
    text = text.translate(CHAR_MAP)
    # Spaces bhi hata do: kitab mein kabhi "قراء ت" likha hota hai,
    # kabhi "قراءت", dono ek hi baat hain.
    text = DIACRITICS.sub("", text)
    return re.sub(r"\s+", "", text)


def pages_overlap(a_start, a_end, b_start, b_end):
    """Chunk ki page range matlooba range se takraati hai ya nahi?"""
    try:
        return int(a_start) <= int(b_end) and int(a_end) >= int(b_start)
    except (TypeError, ValueError):
        return False


def is_correct(meta, expected_bab, exp_start, exp_end, bab_check=True):
    """Chunk sahi hai: bab mile (agar check mumkin ho) AUR page overlap ho.

    FIX (22 Nov 2026): build_v2 ne metadata mein page_start/page_end
    save hi nahi kiye thay, sirf page_range ("351-352") save hua tha.
    Pehli eval run isi liye har sawal par MISS de gayi (0/30), halanke
    zyada tar chunks ankh se sahi thay. Ab page_range se start/end
    nikaal liye jate hain jab alag fields maujood na hon. Yehi fix
    v1 collection par bhi kaam karti hai, wahan bhi sirf page_range hai.
    """
    if bab_check:
        chunk_bab = normalize(meta.get("bab", "") or "")
        if normalize(expected_bab) not in chunk_bab:
            return False
    start = meta.get("page_start")
    end = meta.get("page_end")
    if start is None or end is None:
        page_range = str(meta.get("page_range", "") or "")
        parts = page_range.split("-")
        if len(parts) == 2:
            start, end = parts[0].strip(), parts[1].strip()
    return pages_overlap(start, end, exp_start, exp_end)


# ---------------------------------------------------------------- main run
def main():
    import chromadb
    from sentence_transformers import SentenceTransformer

    started = datetime.now()
    log("AhkameSharyat v2 benchmark - %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    log("Collection: %s" % COLLECTION_NAME)
    log("Model: %s" % MODEL_NAME)
    log("")

    log("Embedding model load kar rahe hain...")
    model = SentenceTransformer(MODEL_NAME)
    client = chromadb.PersistentClient(path=DB_FOLDER)
    collection = client.get_collection(name=COLLECTION_NAME)
    log("Collection mein chunks: %d" % collection.count())
    log("")

    # Pehle ek query se check karo ke is collection mein bab metadata
    # hai bhi ya nahi (v1 mein nahi hoti, to bab check skip hoga).
    probe = collection.query(
        query_embeddings=model.encode(["query: وضو"], show_progress_bar=False).tolist(),
        n_results=1,
    )
    probe_meta = (probe.get("metadatas") or [[]])[0]
    bab_available = bool(probe_meta and probe_meta[0].get("bab"))
    if bab_available:
        log("Bab metadata maujood hai: bab + page overlap dono check honge.")
    else:
        log("WARNING: is collection mein bab metadata NAHI hai, is liye "
            "sirf page overlap check hoga (v1 jaisi collection).")
    log("")

    hits_at_4 = 0
    hits_at_8 = 0
    correct_distances = []
    wrong_top1_distances = []
    results = []

    for idx, (question, exp_bab, exp_start, exp_end, topic, is_roman) in enumerate(QUESTIONS, 1):
        emb = model.encode(["query: " + question],
                           show_progress_bar=False).tolist()
        res = collection.query(query_embeddings=emb, n_results=TOP_K)
        docs = res["documents"][0]
        metas = res["metadatas"][0]
        dists = res["distances"][0]

        first_hit_rank = None
        for rank, meta in enumerate(metas, 1):
            if is_correct(meta, exp_bab, exp_start, exp_end,
                          bab_check=bab_available):
                first_hit_rank = rank
                break
        if first_hit_rank is not None:
            if first_hit_rank <= 4:
                hits_at_4 += 1
            hits_at_8 += 1
            correct_distances.append(dists[first_hit_rank - 1])
        else:
            wrong_top1_distances.append(dists[0])

        label = "Q%02d [%s]%s" % (idx, topic, " (Roman Urdu)" if is_roman else "")
        status = ("HIT @%d" % first_hit_rank) if first_hit_rank else "MISS"
        log("%s %s" % (label, status))
        log("    Sawal: %s" % question)
        log("    Matlooba: bab '%s', pages %s-%s" % (exp_bab, exp_start, exp_end))
        for rank in range(min(4, len(metas))):
            m = metas[rank]
            log("    #%d  dist %.4f  %s | %s | bab: %s"
                % (rank + 1, dists[rank], m.get("volume", "?"),
                   m.get("page_range", "?"), m.get("bab", "") or "(koi bab nahi)"))
        if first_hit_rank is not None:
            log("    Sahi chunk ka text: %s" % docs[first_hit_rank - 1][:150].replace("\n", " "))
        log("")
        results.append((idx, topic, first_hit_rank))

    total = len(QUESTIONS)
    recall4 = 100.0 * hits_at_4 / total if total else 0
    recall8 = 100.0 * hits_at_8 / total if total else 0
    log("=== SUMMARY ===")
    log("Recall@4: %d/%d = %.1f%%" % (hits_at_4, total, recall4))
    log("Recall@8: %d/%d = %.1f%%" % (hits_at_8, total, recall8))
    if correct_distances:
        log("Sahi chunks ki ausat distance: %.4f (%d hits)"
            % (sum(correct_distances) / len(correct_distances), len(correct_distances)))
    if wrong_top1_distances:
        log("Ghalat top-1 chunks ki ausat distance: %.4f (%d misses)"
            % (sum(wrong_top1_distances) / len(wrong_top1_distances),
               len(wrong_top1_distances)))
    log("")
    log("V1 baseline (15-topic keyword benchmark, aasan kasauti): HIT@4 73.3%%")
    log("Ye benchmark sakht hai (bab + page overlap), is liye seedha")
    log("muqabla nahi karta. Asli muqabla: isi script ko v1 collection")
    log("par chalao:  python eval_v2.py bahar_e_shariat")
    log("")

    # Keyword checks (alga, Recall se bahar)
    log("=== KEYWORD CHECKS (kamzor kasauti, Recall mein shamil nahi) ===")
    for question, keyword in KEYWORD_CHECKS:
        emb = model.encode(["query: " + question],
                           show_progress_bar=False).tolist()
        res = collection.query(query_embeddings=emb, n_results=TOP_K)
        docs = res["documents"][0]
        hit = any(keyword in d for d in docs)
        log("%s : %s" % (question, "HIT" if hit else "MISS"))
    log("")

    log("DONE. Benchmark complete.")
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    out_path = os.path.join(
        RESULTS_FOLDER, "eval_v2_%s.txt" % started.strftime("%Y%m%d_%H%M%S"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("")
    print("Results saved to: %s" % out_path)


if __name__ == "__main__":
    main()
