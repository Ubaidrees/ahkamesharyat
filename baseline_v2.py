"""
AhkameSharyat v2 - Phase 0 baseline runner
================================================
Chalane ka tareeqa:
    1. Is file ko C:\\AhkameShariyat-RAG folder mein copy karo.
    2. Wahan se chalao:  python baseline_v2.py
    3. Output screen par bhi dikhega aur C:\\AhkameShariyat-RAG\\results\\
       mein baseline_YYYYMMDD_HHMMSS.txt file mein save bhi ho jayega.
    4. Woh results file share kar dena, wahi hamari baseline hai.

Ye script sirf parhta hai, kuch badalta nahi:
    - Chroma collection sirf kholti hai (get_collection), delete ya create nahi karti.
    - chunks.json aur CSV files sirf parhti hai, likhti nahi.
    - Sirf results/ folder mein ek nayi text file banati hai.

Is mein tumhari paanchon test files ek jagah jama hain, do theekiyon ke saath
(jo diagnosis mein pakri gayi theen):
    1. direct_test ka page 307 wala nishan ab sirf exact "307-307" par nahi,
       balkay page_range ke 307 ko OVERLAP karne par lagta hai, aur har
       chunk ka text bhi print hota hai, taake sahi chunk pehchana ja sake.
    2. search_test ka "Total matches" ab asal total hai, pehle 5 par
       rukne ki wajah se adhoora nahi.
    3. batch_test mein HIT@8 ke saath HIT@4 bhi napa jata hai, kyunki
       asal app sirf top 4 chunks use karti hai.
"""

import json
import os
import re
import sys
from datetime import datetime

import pandas as pd
from bs4 import BeautifulSoup

RAG_FOLDER = r"C:\AhkameShariyat-RAG"
DB_FOLDER = os.path.join(RAG_FOLDER, "vector_db")
CHUNKS_FILE = os.path.join(RAG_FOLDER, "processed", "chunks.json")
INPUT_FOLDER = os.path.join(RAG_FOLDER, "db_export")
RESULTS_FOLDER = os.path.join(RAG_FOLDER, "results")

TARGET_PAGE = 307

# ---------------------------------------------------------------- log helper
lines = []


def log(text=""):
    print(text)
    lines.append(text)


# ---------------------------------------------------------------- shared helpers
MASLA_PATTERN = re.compile(r'مسئلہ\s*[۰-۹0-9]+')
FOOTNOTE_START = re.compile(r'^\s*(?:&nbsp;)?\d+…')
PAGE_SEPARATOR = re.compile(r'^م[ـ]+دین[ـ]*ہ$')


def extract_main_paragraphs(html):
    if not isinstance(html, str) or not html.strip():
        return []
    soup = BeautifulSoup(html, "html.parser")
    paragraphs = soup.find_all("p")
    main_parts = []
    for p in paragraphs:
        text = p.get_text(separator=' ', strip=True)
        text = re.sub(r'\s+', ' ', text).strip()
        if not text:
            continue
        if FOOTNOTE_START.match(text):
            continue
        if PAGE_SEPARATOR.match(text):
            continue
        main_parts.append(text)
    return main_parts


def parse_page_range(page_range):
    """'305-308' -> (305, 308). '307' -> (307, 307). Kharab value -> None."""
    try:
        parts = str(page_range).split('-')
        start = int(parts[0])
        end = int(parts[1]) if len(parts) > 1 else start
        return (start, end)
    except (ValueError, IndexError):
        return None


def range_contains_page(page_range, page):
    parsed = parse_page_range(page_range)
    if parsed is None:
        return False
    return parsed[0] <= page <= parsed[1]


# ---------------------------------------------------------------- 1. diagnose
def section_diagnose():
    log("=" * 60)
    log("1. DIAGNOSE - collection aur chunk lengths")
    log("=" * 60)
    try:
        import chromadb
        chroma_client = chromadb.PersistentClient(path=DB_FOLDER)
        collection = chroma_client.get_collection(name="bahar_e_shariat")
        log("Collection metadata: %s" % (collection.metadata,))
        all_docs = collection.get(limit=2000)["documents"]
        lengths = [len(d) for d in all_docs]
        log("Total chunks fetched: %d" % len(lengths))
        if lengths:
            log("Min length: %d" % min(lengths))
            log("Max length: %d" % max(lengths))
            log("Avg length: %.1f" % (sum(lengths) / len(lengths)))
            log("")
            log("5 sabse chhote chunks:")
            for d in sorted(all_docs, key=len)[:5]:
                log(repr(d[:150]))
                log("---")
        log("")
        log("Collection count: %d" % collection.count())
    except Exception as e:
        log("DIAGNOSE FAILED: %s" % e)
    log("")


# ---------------------------------------------------------------- 2. masla pattern coverage
def section_masla_pattern():
    log("=" * 60)
    log("2. MASLA PATTERN COVERAGE - kitne pages/paragraphs mein masla number hai")
    log("=" * 60)
    try:
        volumes = {
            "Jild 1": "volume_one.csv",
            "Jild 2": "volume_two.csv",
            "Jild 3": "volume_three.csv",
        }
        total_rows = 0
        rows_with_masla = 0
        total_paragraphs = 0
        paragraphs_with_masla = 0
        for volume_name, filename in volumes.items():
            filepath = os.path.join(INPUT_FOLDER, filename)
            df = pd.read_csv(filepath)
            df = df.dropna(subset=["text_with_html"])
            for html in df["text_with_html"].astype(str).tolist():
                total_rows += 1
                paras = extract_main_paragraphs(html)
                row_text = " ".join(paras)
                if MASLA_PATTERN.search(row_text):
                    rows_with_masla += 1
                for p in paras:
                    total_paragraphs += 1
                    if MASLA_PATTERN.search(p):
                        paragraphs_with_masla += 1
        log("Total rows: %d" % total_rows)
        log("Rows containing at least one masla number: %d (%.1f%%)"
            % (rows_with_masla, 100 * rows_with_masla / total_rows if total_rows else 0))
        log("Total main-text paragraphs: %d" % total_paragraphs)
        log("Paragraphs containing masla marker: %d (%.1f%%)"
            % (paragraphs_with_masla,
               100 * paragraphs_with_masla / total_paragraphs if total_paragraphs else 0))
    except Exception as e:
        log("MASLA PATTERN CHECK FAILED: %s" % e)
    log("")


# ---------------------------------------------------------------- 3. keyword existence (search_test, fixed)
def section_keyword_existence():
    log("=" * 60)
    log("3. KEYWORD EXISTENCE - sharmgah / farj wale chunks chunks.json mein")
    log("=" * 60)
    try:
        with open(CHUNKS_FILE, 'r', encoding='utf-8') as f:
            chunks = json.load(f)
        matches = [c for c in chunks
                   if 'شرمگاہ' in c['text'] or 'فرج' in c['text']]
        log("Total chunks: %d" % len(chunks))
        log("Chunks containing sharmgah ya farj: %d (asal total, pehle 5 par nahi ruka)"
            % len(matches))
        for c in matches[:5]:
            log("[%s, %s]: %s" % (c['volume'], c['page_range'], c['text'][:150]))
            log("---")
    except Exception as e:
        log("KEYWORD CHECK FAILED: %s" % e)
    log("")


# ---------------------------------------------------------------- 4 + 5. retrieval tests (needs model + Chroma)
def section_retrieval_tests():
    log("=" * 60)
    log("4. DIRECT TEST - page 307 wali ground truth (overlap check + text)")
    log("5. BATCH TEST - 15 topics, HIT@4 aur HIT@8")
    log("=" * 60)
    try:
        import chromadb
        from sentence_transformers import SentenceTransformer

        log("Loading embedding model (intfloat/multilingual-e5-base)...")
        embed_model = SentenceTransformer('intfloat/multilingual-e5-base')
        chroma_client = chromadb.PersistentClient(path=DB_FOLDER)
        collection = chroma_client.get_collection(name="bahar_e_shariat")
        log("Collection ready.")
        log("")

        # ---- 4. direct test
        test_queries = [
            "شرمگاہ کو چھونے سے وضو ٹوٹ جاتا ہے",
            "عورت کے آگے سے رطوبت نکلنا وضو",
            "ساتر کو ہاتھ لگنا وضو",
        ]
        for q in test_queries:
            log("QUERY: %s" % q)
            embedding = embed_model.encode([f"query: {q}"]).tolist()
            results = collection.query(query_embeddings=embedding, n_results=8)
            for rank, (doc, meta, dist) in enumerate(zip(
                    results['documents'][0], results['metadatas'][0],
                    results['distances'][0]), start=1):
                marker = " <-- CONTAINS PAGE 307!" \
                    if range_contains_page(meta['page_range'], TARGET_PAGE) else ""
                log("  #%d [%s, %s] dist=%.4f%s"
                    % (rank, meta['volume'], meta['page_range'], dist, marker))
                log("      %s" % doc[:200].replace("\n", " "))
            log("")

        # ---- 5. batch test
        test_cases = [
            ("وضو کے بعد نیند آنا", "جھونکے"),
            ("منہ بھر کر قے آنا وضو", "قے"),
            ("زخم سے خون بہنا وضو", "زخم"),
            ("روزہ میں بھول کر کھانا", "بھول"),
            ("نماز میں سجدہ سہو کب واجب ہے", "سجدہ"),
            ("زکاۃ کب فرض ہوتی ہے", "زکاۃ"),
            ("حیض کا بیان", "حیض"),
            ("نماز میں قرأت کی غلطی", "قرأت"),
            ("روزہ توڑنے کا کفارہ", "کفارہ"),
            ("جنابت کا غسل", "غسل"),
            ("تیمم کا طریقہ", "تیمم"),
            ("نماز میں سہو کا مسئلہ", "سہو"),
            ("عورت کا استحاضہ", "استحاضہ"),
            ("قربانی کا مسئلہ", "قربانی"),
            ("طلاق کا بیان", "طلاق"),
        ]
        hits_4 = 0
        hits_8 = 0
        for query, expected_keyword in test_cases:
            embedding = embed_model.encode([f"query: {query}"]).tolist()
            results = collection.query(query_embeddings=embedding, n_results=8)
            docs = results['documents'][0]
            found_4 = any(expected_keyword in d for d in docs[:4])
            found_8 = any(expected_keyword in d for d in docs)
            if found_4:
                hits_4 += 1
            if found_8:
                hits_8 += 1
            log("[HIT@4: %s | HIT@8: %s] %s (looking for: %s)"
                % ("YES" if found_4 else "no", "YES" if found_8 else "no",
                   query, expected_keyword))
        log("")
        log("BATCH TOTAL: %d/%d HIT@4 = %.1f%% | %d/%d HIT@8 = %.1f%%"
            % (hits_4, len(test_cases), 100 * hits_4 / len(test_cases),
               hits_8, len(test_cases), 100 * hits_8 / len(test_cases)))
    except Exception as e:
        log("RETRIEVAL TESTS FAILED: %s" % e)
    log("")


def main():
    started = datetime.now()
    log("AhkameSharyat v2 - Phase 0 baseline")
    log("Run at: %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    log("RAG folder: %s" % RAG_FOLDER)
    log("")

    section_diagnose()
    section_masla_pattern()
    section_keyword_existence()
    section_retrieval_tests()

    log("DONE. Baseline complete.")
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    out_path = os.path.join(
        RESULTS_FOLDER,
        "baseline_%s.txt" % started.strftime("%Y%m%d_%H%M%S"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("")
    print("Results saved to: %s" % out_path)


if __name__ == "__main__":
    main()
