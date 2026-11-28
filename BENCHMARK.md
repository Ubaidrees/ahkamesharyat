# Benchmark methodology

`benchmark_questions.csv` holds the 84 questions used to measure
AhkameSharyat's retrieval, with the verified ground truth for each:
the volume, the expected chapter (bab), and the page range, taken
from a full index of the book's 315 chapters.

**Scoring rule.** A question counts as a hit at rank k when a chunk
inside the system's top k results matches the expected chapter AND
its page range overlaps the expected range AND it comes from the
expected volume. Recall@4 uses the top 4 (the app answers from the
top 5); Recall@8 uses the top 8.

**Pipeline measured.** The same retrieval the live backend runs:
fetch top 20 by vector similarity, merge keyword-matched chunks,
rerank with keyword and chapter boosts. The translation step is
not part of the offline test, so the 8 Roman Urdu questions score
lower here than in the live app, where they are translated first.

**Results (27 Nov 2026).** Recall@4 86.9% (73/84), Recall@8 89.3%
(75/84). Urdu script subset: 94.7% at rank 4. A refusal simulation
at the app's distance threshold (0.20) refused 3 questions, all of
them questions the retriever had genuinely missed; on this
benchmark it never refused a question it could have answered.

**Known misses.** Two genuine Urdu misses: rajat (general divorce
passages crowd out the specific chapter) and ghasb (a similar
sounding word, chheen vs chheenk, misleads the keyword merge).
The remaining misses are Roman Urdu questions measured without
the translation step.

**Held-out set.** A separate set of 18 questions was frozen on
28 Nov 2026 and is never used for tuning. It will be run once,
after retrieval changes are final, as an untouched check on the
numbers above. It is deliberately not published here yet, so it
stays unseen.
