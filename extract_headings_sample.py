"""
AhkameSharyat v2 - Phase 1 heading sampler
================================================
Chalane ka tareeqa (baseline wali tarah):
    1. Is file ko C:\\AhkameShariyat-RAG folder mein copy karo.
    2. Wahan se chalao:  python extract_headings_sample.py
    3. Output screen par bhi dikhega aur C:\\AhkameShariyat-RAG\\results\\
       mein headings_sample_YYYYMMDD_HHMMSS.txt file mein save bhi ho jayega.
    4. Woh results file share kar dena. Us se pata chalega ke kitab ke
       bab ki headings asal HTML mein kis shakal mein hain, taake
       chunking v5 mein heading pakarne ka tareeqa sahi design ho.

Ye script sirf parhta hai, kuch badalta nahi:
    - db_export ki CSV files sirf parhti hai, likhti nahi.
    - Sirf results/ folder mein ek nayi text file banati hai.
"""

import os
import re
import sys
from datetime import datetime

import pandas as pd
from bs4 import BeautifulSoup

# Default: Ubaid ke PC wala folder. Test ke liye pehla argument
# koi aur folder bhi diya ja sakta hai:
#     python extract_headings_sample.py C:\koi\aur\folder
RAG_FOLDER = sys.argv[1] if len(sys.argv) > 1 else r"C:\AhkameShariyat-RAG"
INPUT_FOLDER = os.path.join(RAG_FOLDER, "db_export")
RESULTS_FOLDER = os.path.join(RAG_FOLDER, "results")

VOLUMES = {
    "Jild 1": "volume_one.csv",
    "Jild 2": "volume_two.csv",
    "Jild 3": "volume_three.csv",
}

# Bab jaisi heading ki nishani: chhota text jis mein ye lafz hon
HEADING_WORDS = ["بیان", "کتاب", "باب", "فصل"]

lines = []


def log(text=""):
    print(text)
    lines.append(text)


def element_info(el):
    """Ek HTML element ki shakal: tag, class, text (pehle 200 chars)."""
    tag = el.name
    classes = " ".join(el.get("class", [])) if el.get("class") else "-"
    text = el.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    return tag, classes, text


def looks_like_heading(text):
    """Chhota text jo bab ki heading lagta ho."""
    if not text or len(text.split()) > 15:
        return False
    if "کا بیان" in text or "کی بیان" in text:
        return True
    if text.startswith(("کتاب", "باب", "فصل")):
        return True
    return False


def load_pages():
    """Teeno volumes se (volume, page, html) rows ki list."""
    pages = []
    for volume_name, filename in VOLUMES.items():
        filepath = os.path.join(INPUT_FOLDER, filename)
        df = pd.read_csv(filepath)
        df = df.dropna(subset=["text_with_html"])
        for _, row in df.iterrows():
            pages.append((volume_name, row.get("page_number"), str(row["text_with_html"])))
    return pages


def section_census(pages):
    log("=" * 60)
    log("1. TAG / CLASS CENSUS - headings kisi alag tag ya class mein hain?")
    log("=" * 60)
    tag_counts = {}
    class_counts = {}
    for _, _, html in pages:
        soup = BeautifulSoup(html, "html.parser")
        for el in soup.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "div", "span"]):
            tag_counts[el.name] = tag_counts.get(el.name, 0) + 1
            for cls in el.get("class", []):
                class_counts[cls] = class_counts.get(cls, 0) + 1
    log("Tags:")
    for tag, n in sorted(tag_counts.items(), key=lambda kv: -kv[1]):
        log("  %s: %d" % (tag, n))
    log("")
    log("Classes (top 20):")
    for cls, n in sorted(class_counts.items(), key=lambda kv: -kv[1])[:20]:
        log("  %s: %d" % (cls, n))
    if not class_counts:
        log("  (koi class attribute nahi mila)")
    log("")


def section_candidates(pages):
    log("=" * 60)
    log("2. CANDIDATE HEADINGS - pehle 60 chhote 'bayan' wale headings")
    log("=" * 60)
    found = 0
    for volume, page, html in pages:
        soup = BeautifulSoup(html, "html.parser")
        for el in soup.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "div"]):
            _, classes, text = element_info(el)
            if looks_like_heading(text):
                log("[%s, page %s] <%s class='%s'> %s" % (volume, page, el.name, classes, text))
                found += 1
                if found >= 60:
                    log("  ... (60 dikha diye, baaki file mein nahi, sirf ginti ke liye)")
                    log("Total candidate headings (pehle 60 tak): %d" % found)
                    log("")
                    return
    log("Total candidate headings: %d" % found)
    log("")


def section_roza_context(pages):
    log("=" * 60)
    log("3. ROZA BAB - 'روزے کا بیان' ke aas paas ka context")
    log("=" * 60)
    shown = 0
    for volume, page, html in pages:
        soup = BeautifulSoup(html, "html.parser")
        elements = soup.find_all(["p", "h1", "h2", "h3", "h4", "h5", "h6", "div"])
        for i, el in enumerate(elements):
            _, _, text = element_info(el)
            if "روز" in text and "بیان" in text and len(text.split()) <= 15:
                log("MATCH [%s, page %s]:" % (volume, page))
                for j in range(max(0, i - 3), min(len(elements), i + 4)):
                    tag, classes, t = element_info(elements[j])
                    mark = " >>>" if j == i else ""
                    log("  <%s class='%s'> %s%s" % (tag, classes, t[:200], mark))
                log("---")
                shown += 1
                if shown >= 5:
                    log("")
                    return
    if shown == 0:
        log("Roza bab jaisa koi heading match nahi mila.")
    log("")


def section_raw_html(pages):
    log("=" * 60)
    log("4. RAW HTML SAMPLE - roza bab wale page ka asal HTML")
    log("=" * 60)
    for volume, page, html in pages:
        if "روز" in html and "بیان" in html:
            log("Page: [%s, page %s]" % (volume, page))
            log(html[:3000])
            log("")
            return
    log("Koi page nahi mila jis mein roz + bayan dono hon.")
    log("")


def main():
    started = datetime.now()
    log("AhkameSharyat v2 - Phase 1 heading sampler")
    log("Run at: %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    log("RAG folder: %s" % RAG_FOLDER)
    log("")

    try:
        pages = load_pages()
        log("Total pages loaded: %d" % len(pages))
        log("")
    except Exception as e:
        log("PAGES LOAD FAILED: %s" % e)
        pages = []

    if pages:
        try:
            section_census(pages)
        except Exception as e:
            log("CENSUS FAILED: %s" % e)
        try:
            section_candidates(pages)
        except Exception as e:
            log("CANDIDATES FAILED: %s" % e)
        try:
            section_roza_context(pages)
        except Exception as e:
            log("ROZA CONTEXT FAILED: %s" % e)
        try:
            section_raw_html(pages)
        except Exception as e:
            log("RAW HTML FAILED: %s" % e)

    log("DONE. Heading sample complete.")
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    out_path = os.path.join(
        RESULTS_FOLDER,
        "headings_sample_%s.txt" % started.strftime("%Y%m%d_%H%M%S"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("")
    print("Results saved to: %s" % out_path)


if __name__ == "__main__":
    main()
