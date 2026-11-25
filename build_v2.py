"""
AhkameSharyat v2 - Phase 1 (chunking v5) + Phase 2 (context-rich embeddings)
============================================================================
Chalane ka tareeqa (baseline wali tarah):
    1. Is file ko C:\\AhkameShariyat-RAG folder mein copy karo.
    2. Wahan se chalao:  python build_v2.py
       (Sirf chunks banana ho, embedding skip karni ho, to:)
                         python build_v2.py chunks-only
    3. Output screen par bhi dikhega aur C:\\AhkameShariyat-RAG\\results\\
       mein build_v2_YYYYMMDD_HHMMSS.txt file mein save bhi ho jayega.
    4. Woh results file share kar dena.

Ye script kya karta hai, aur kyun (diagnosis se):
    - Chunks dobara banata hai, lekin is dafa har chunk ke sath us ke
      BAB aur KITAB ka naam save hota hai. Headings ki pehchan text se
      hoti hai (chhota paragraph jo "ka bayan" par khatam ho ya "Kitab"
      se shuru ho), kyunki headings sample ne dikhaya ke HTML mein
      headings ka koi alag tag ya class hai hi nahi.
    - Heading kabhi pichle chunk mein merge nahi hoti: heading milte hi
      pichla chunk band ho jata hai aur naya bab shuru ho jata hai.
      Koi chunk do babon ko nahi milata.
    - Masla number sirf paragraph ki SHURUAAT par naya chunk kholta hai.
      Paragraph ke beech mein kisi purane masle ka hawala ab chunk
      nahi kaat ta. Ek paragraph mein kai masail hon to woh jumle ki
      had (۔) par alag kiye jate hain.
    - Chhota masla kabhi phenka nahi jata. 15 words wala usool sirf
      un tukron par hai jin mein koi masla hai hi nahi.
    - Bara masla 400 words par kat jaye to us ka doosra hissa masle
      ki pehli line ke sath shuru hota hai, taake anjaan tukra na bane.
    - Embedding mein chunk ke text ke aage us ka bab likha jata hai,
      maslan: passage: [Bab: Wuzu todne wali cheezon ka bayan] <text>
      Kitab ka asal text saaf hi rehta hai, jo Chroma mein save hota
      hai aur jawab likhte waqt model ko dikhta hai.

Ye script kya NAHI badalta:
    - processed\\chunks.json aur bahar_e_shariat collection ko
      chhoota hi nahi. Naya chunks file hai processed\\chunks_v2.json
      aur nayi collection hai bahar_e_shariat_v2. Purana system
      jaisa ka jaisa rehta hai, muqabla aur wapsi dono mumkin hain.
    - db_export ki CSV files sirf parhi jati hain, likhi nahi jati.
"""

import json
import os
import re
import sys
from datetime import datetime

import pandas as pd
from bs4 import BeautifulSoup

# Default: Ubaid ke PC wala folder. 'chunks-only' kahin bhi argument
# ho to embedding skip hoti hai; test ke liye folder bhi diya ja
# sakta hai:  python build_v2.py C:\koi\aur\folder chunks-only
_ARGS = sys.argv[1:]
CHUNKS_ONLY = "chunks-only" in _ARGS
_FOLDER_ARGS = [a for a in _ARGS if a != "chunks-only"]
RAG_FOLDER = _FOLDER_ARGS[0] if _FOLDER_ARGS else r"C:\AhkameShariyat-RAG"
INPUT_FOLDER = os.path.join(RAG_FOLDER, "db_export")
OUTPUT_FOLDER = os.path.join(RAG_FOLDER, "processed")
DB_FOLDER = os.path.join(RAG_FOLDER, "vector_db")
RESULTS_FOLDER = os.path.join(RAG_FOLDER, "results")

VOLUMES = {
    "Jild 1": "volume_one.csv",
    "Jild 2": "volume_two.csv",
    "Jild 3": "volume_three.csv",
}

MAX_WORDS_PER_CHUNK = 400
MIN_WORDS_NON_MASLA = 15
BATCH_SIZE = 50
EMBED_MODEL = "intfloat/multilingual-e5-base"
NEW_COLLECTION = "bahar_e_shariat_v2"

# Masla number: Urdu/Persian digits (۰-۹), Arabic-Indic digits (٠-٩)
# aur Latin digits, teeno qubool hain. Purane pattern mein Arabic-Indic
# digits (٠-٩) nahi thay.
MASLA_PATTERN = re.compile(r"مسئلہ\s*[۰-۹٠-٩0-9]+")
MASLA_START = re.compile(r"^\s*مسئلہ\s*[۰-۹٠-٩0-9]+")
FOOTNOTE_START = re.compile(r"^\s*(?:&nbsp;)?\d+…")
PAGE_SEPARATOR = re.compile(r"^م[ـ]+دین[ـ]*ہ$")
# Hawala wali line: "ص ۲۸" jaisi page reference (kitab ka hawala)
PAGE_REF = re.compile(r"\bص\s*[۰-۹٠-٩0-9]+")

lines = []


def log(text=""):
    print(text)
    lines.append(text)


def clean_text(text):
    """Heading jaisi safai: '>>>' markers aur extra spaces hatao."""
    text = text.replace(">>>", " ").replace("کابیان", "کا بیان")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_main_paragraphs(html):
    """HTML se main-text paragraphs (v4 jaisa, footnotes/page-sep hata kar)."""
    if not isinstance(html, str) or not html.strip():
        return []
    soup = BeautifulSoup(html, "html.parser")
    paragraphs = soup.find_all("p")
    main_parts = []
    for p in paragraphs:
        text = p.get_text(separator=" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue
        if FOOTNOTE_START.match(text):
            continue
        if PAGE_SEPARATOR.match(text):
            continue
        main_parts.append(text)
    return main_parts


def classify_heading(text):
    """Paragraph heading hai ya nahi? 'kitab', 'bab' ya None.

    Sample se saboot: headings chhote paragraphs hain jo 'ka bayan'
    par khatam hote hain ya 'Kitab' se shuru hote hain. Hawala wale
    paragraphs (jin mein 'ص' page reference ho ya ':' ho) heading
    nahi hote, chahe un mein 'ka bayan' aata bhi ho.
    """
    t = clean_text(text)
    words = t.split()
    if not t or len(words) > 8:
        return None
    if MASLA_START.match(t) or t.startswith("حدیث"):
        return None
    if FOOTNOTE_START.match(t):
        return None
    if PAGE_REF.search(t) or ":" in t:
        return None
    if t.startswith("کتاب") and len(words) <= 6:
        return ("kitab", t)
    if t.endswith(("کا بیان", "کے بیان", "کی بیان")):
        # Hissa wale unwan (maslan 'Zakat o Roza ke masail ka bayan')
        # kitab ki satah ke hain; baaki bab hain.
        if t.startswith("حصہ") or "حصہ" in t:
            return ("kitab", t)
        return ("bab", t)
    return None


def split_by_masla(para):
    """Ek paragraph ko masla-markers par tukron mein baanto.

    Sirf woh marker naya tukra kholta hai jo paragraph ki shuruaat
    par ho, ya pichle jumle ki had (۔ . ! ؟) ke baad aaye. Beech
    mein aane wala hawala ('jaisa ke masla 3 mein guzra') tukra
    nahi kaat ta.
    """
    segments = []
    matches = list(MASLA_PATTERN.finditer(para))
    if not matches:
        return [(None, para)]
    starts = []
    for m in matches:
        if m.start() == 0:
            starts.append(m.start())
        else:
            # Marker se pehle wala aakhri ghair-space harf dekho:
            # "۔ " ke baad aane wala marker naya masla hai, lekin
            # "۔" ke baghair beech mein aane wala hawala nahi.
            before = para[:m.start()].rstrip()
            if before and before[-1] in "۔.!؟":
                starts.append(m.start())
    if not starts:
        return [(None, para)]
    starts.append(len(para))
    for i in range(len(starts) - 1):
        seg = para[starts[i]:starts[i + 1]].strip()
        if seg:
            m = MASLA_PATTERN.search(seg)
            segments.append((m.group(0) if m else None, seg))
    return segments


def masla_number_of(marker):
    """'مسئلہ ۴' se sirf number nikaalo (metadata ke liye)."""
    if not marker:
        return ""
    m = re.search(r"[۰-۹٠-٩0-9]+", marker)
    return m.group(0) if m else ""


class Chunker:
    """Ek volume ke chunks banana, bab/kitab ka track rakhte hue."""

    def __init__(self, volume_name):
        self.volume = volume_name
        self.chunks = []
        self.chunk_id = 0
        self.kitab = ""
        self.bab = ""
        self.parts = []
        self.first_page = None
        self.last_page = None
        self.has_masla = False
        self.masla_no = ""
        self.part_no = 1
        self.opening_line = ""
        self.pending_prefix = ""
        # Cap par katne par True: flush() masla ki pehchan (masla
        # number, part number) agle hisse ke liye bacha kar rakhta hai.
        self.cap_pending = False
        self.stats = {
            "dropped_short": 0,
            "cap_splits": 0,
            "multi_masla_paras": 0,
            "headings_found": 0,
        }

    def word_count(self):
        return len(" ".join(self.parts).split())

    def flush(self):
        if not self.parts:
            return
        text = " ".join(self.parts)
        words = text.split()
        if not self.has_masla and len(words) < MIN_WORDS_NON_MASLA:
            self.stats["dropped_short"] += 1
            self.parts = []
            self.first_page = None
            self.last_page = None
            self.has_masla = False
            self.masla_no = ""
            self.part_no = 1
            self.opening_line = ""
            return
        chunk = {
            "id": "%s_%d" % (self.volume.replace(" ", "_"), self.chunk_id),
            "volume": self.volume,
            "page_start": self.first_page,
            "page_end": self.last_page,
            "page_range": "%s-%s" % (self.first_page, self.last_page),
            "kitab": self.kitab,
            "bab": self.bab,
            "masla_number": self.masla_no,
            "part": self.part_no,
            "text": text,
        }
        self.chunks.append(chunk)
        self.chunk_id += 1
        self.parts = []
        self.first_page = None
        self.last_page = None
        if self.cap_pending:
            # Cap wala kata: masla number, part number aur opening
            # line agle hisse ke liye bache rehte hain.
            self.cap_pending = False
        else:
            self.has_masla = False
            self.masla_no = ""
            self.part_no = 1
            self.opening_line = ""

    def add_segment(self, text, page_num, masla_marker):
        """Ek masla-segment ya aam paragraph current chunk mein joro."""
        if masla_marker:
            # Naya masla: pichla chunk band karo (agar us mein masla
            # tha ya kaafi content hai); warna intro usi chunk mein
            # rehne do aur naya masla usi mein shuru ho.
            if self.has_masla and self.parts:
                self.flush()
            self.has_masla = True
            self.masla_no = masla_number_of(masla_marker)
            self.part_no = 1
            # Masle ki pehli line (pehla jumla) yaad rakho, taake
            # cap par katne par doosra hissa is ke sath shuru ho.
            first_sentence = re.split(r"[۔.!؟]", text, maxsplit=1)[0].strip()
            self.opening_line = first_sentence
        if self.pending_prefix:
            text = self.pending_prefix + " " + text
            self.pending_prefix = ""
        if not self.parts:
            self.first_page = page_num
        # Lafz dar lafz joro, taake ek bohut lamba paragraph bhi
        # cap par kat sake (poora paragraph ek hi chunk mein nahi).
        words = text.split()
        idx = 0
        while idx < len(words):
            if self.pending_prefix and not self.parts:
                words = self.pending_prefix.split() + words[idx:]
                idx = 0
                self.pending_prefix = ""
            if not self.parts and self.first_page is None:
                # Cap par katne ke baad doosra hissa: page wahi hai
                # jahan se masla shuru hua tha.
                self.first_page = getattr(self, "resume_first_page", None) or page_num
            room = MAX_WORDS_PER_CHUNK - self.word_count()
            if room <= 0:
                self._cap_flush()
                room = MAX_WORDS_PER_CHUNK
            take = words[idx:idx + room]
            self.parts.append(" ".join(take))
            self.last_page = page_num
            idx += len(take)
            if idx < len(words):
                self._cap_flush()

    def _cap_flush(self):
        """Cap par flush: pehle current hissa apne part number ke
        sath save karo, PHIR agle hisse ke liye part number barhao
        aur masle ki pehli line prefix ke tor par rakho, taake agla
        hissa anjaan tukra na bane."""
        if self.has_masla and self.opening_line:
            self.pending_prefix = self.opening_line
            self.resume_first_page = self.first_page
            self.cap_pending = True
        self.stats["cap_splits"] += 1
        self.flush()
        if self.cap_pending is False and self.pending_prefix:
            # flush() ne cap_pending istemal kar liya; agla part number
            self.part_no += 1

    def process_page(self, page_num, paragraphs):
        for para in paragraphs:
            heading = classify_heading(para)
            if heading:
                # Naya bab shuru: cap wala pending prefix purane
                # masle ka tha, naye bab mein nahi jana chahiye.
                self.pending_prefix = ""
                self.cap_pending = False
                level, name = heading
                # Wahi heading dobara (page header ki dohraai) aur
                # chunk abhi khaali hai: dobara flush nahi karna.
                if level == "bab" and name == self.bab and not self.parts:
                    continue
                if level == "kitab" and name == self.kitab and not self.parts:
                    continue
                self.flush()
                self.stats["headings_found"] += 1
                if level == "kitab":
                    self.kitab = name
                    self.bab = ""
                else:
                    self.bab = name
                continue
            segments = split_by_masla(para)
            if len(segments) > 1:
                self.stats["multi_masla_paras"] += 1
            for marker, seg in segments:
                self.add_segment(seg, page_num, marker)


def build_chunks():
    all_chunks = []
    total_stats = {"dropped_short": 0, "cap_splits": 0,
                   "multi_masla_paras": 0, "headings_found": 0}
    for volume_name, filename in VOLUMES.items():
        filepath = os.path.join(INPUT_FOLDER, filename)
        log("Processing %s (%s)..." % (volume_name, filename))
        df = pd.read_csv(filepath)
        df = df.dropna(subset=["text_with_html"])
        df = df[df["text_with_html"].str.strip() != ""]
        df = df.reset_index(drop=True)
        log("  %d valid rows mile." % len(df))
        chunker = Chunker(volume_name)
        for i in range(len(df)):
            # pandas page_number numpy int deta hai, JSON mein
            # likhne ke liye saaf Python int chahiye.
            page_num = int(df["page_number"].iloc[i])
            html = str(df["text_with_html"].iloc[i])
            paragraphs = extract_main_paragraphs(html)
            chunker.process_page(page_num, paragraphs)
        chunker.flush()
        log("  %d chunks bane is volume se." % len(chunker.chunks))
        for key in total_stats:
            total_stats[key] += chunker.stats[key]
        all_chunks.extend(chunker.chunks)
    return all_chunks, total_stats


def build_embeddings(chunks):
    """Phase 2: chunks_v2 ko embed karke nayi collection banao."""
    import chromadb
    from sentence_transformers import SentenceTransformer

    log("")
    log("Phase 2: Embedding model load kar rahe hain...")
    model = SentenceTransformer(EMBED_MODEL)
    log("  Model load ho gaya.")
    log("ChromaDB connect kar rahe hain...")
    client = chromadb.PersistentClient(path=DB_FOLDER)
    try:
        client.delete_collection(name=NEW_COLLECTION)
    except Exception:
        pass
    collection = client.create_collection(
        name=NEW_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )
    log("  Collection %s ready hai." % NEW_COLLECTION)
    total = len(chunks)
    for i in range(0, total, BATCH_SIZE):
        batch = chunks[i:i + BATCH_SIZE]
        texts = [c["text"] for c in batch]
        ids = [c["id"] for c in batch]
        metadatas = [{
            "volume": c["volume"],
            "page_range": c["page_range"],
            "bab": c["bab"] or "",
            "kitab": c["kitab"] or "",
            "masla_number": c["masla_number"] or "",
            "part": c["part"],
        } for c in batch]
        # Bab sirf embedding mein jorta hai; document saaf text rehta hai.
        labels = [c["bab"] or c["kitab"] or "نامعلوم" for c in batch]
        texts_with_prefix = [
            "passage: [%s] %s" % (label, t)
            for label, t in zip(labels, texts)
        ]
        embeddings = model.encode(texts_with_prefix,
                                  show_progress_bar=False).tolist()
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )
        done = min(i + BATCH_SIZE, total)
        log("  %d/%d chunks process ho gaye..." % (done, total))
    log("DONE! Saare %d chunks %s mein save ho gaye." % (total, NEW_COLLECTION))
    log("Collection count (verify): %d" % collection.count())


def main():
    started = datetime.now()
    log("AhkameSharyat v2 - Phase 1 + Phase 2 (build_v2)")
    log("Run at: %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    log("RAG folder: %s" % RAG_FOLDER)
    log("Chunks only mode: %s" % CHUNKS_ONLY)
    log("")

    log("Phase 1: Chunking v5 - bab/kitab metadata ke sath...")
    chunks, stats = build_chunks()
    log("")
    log("Total chunks v2: %d" % len(chunks))

    # Stats: kitne chunks ke sath bab hai, kitne babs hain
    with_bab = sum(1 for c in chunks if c["bab"])
    with_masla = sum(1 for c in chunks if c["masla_number"])
    babs = {}
    for c in chunks:
        if c["bab"]:
            babs[c["bab"]] = babs.get(c["bab"], 0) + 1
    log("Chunks jin ke sath bab hai: %d (%.1f%%)"
        % (with_bab, 100 * with_bab / len(chunks) if chunks else 0))
    log("Chunks jin ke sath masla number hai: %d (%.1f%%)"
        % (with_masla, 100 * with_masla / len(chunks) if chunks else 0))
    log("Kul babs mile: %d" % len(babs))
    log("Headings mili: %d (kitab + bab)" % stats["headings_found"])
    log("Multi-masla paragraphs (andar se kaate gaye): %d"
        % stats["multi_masla_paras"])
    log("Cap par kate gaye chunks: %d" % stats["cap_splits"])
    log("Chhote non-masla tukre (drop kiye gaye): %d" % stats["dropped_short"])
    log("")
    log("Top 10 babs (chunks ki ginti):")
    for bab, n in sorted(babs.items(), key=lambda kv: -kv[1])[:10]:
        log("  %s: %d" % (bab, n))
    log("")
    log("Sample chunks (pehle 3, metadata ke sath):")
    for c in chunks[:3]:
        log("  [%s | %s | %s | masla %s | part %d] %s"
            % (c["volume"], c["page_range"], c["bab"] or "(koi bab nahi)",
               c["masla_number"] or "-", c["part"], c["text"][:150]))
    log("")

    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    out_file = os.path.join(OUTPUT_FOLDER, "chunks_v2.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)
    log("Chunks save ho gaye: %s" % out_file)

    if not CHUNKS_ONLY:
        build_embeddings(chunks)
    else:
        log("Chunks-only mode: embedding skip ki gayi.")

    log("")
    log("DONE. Build v2 complete.")
    os.makedirs(RESULTS_FOLDER, exist_ok=True)
    out_path = os.path.join(
        RESULTS_FOLDER,
        "build_v2_%s.txt" % started.strftime("%Y%m%d_%H%M%S"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("")
    print("Results saved to: %s" % out_path)


if __name__ == "__main__":
    main()
