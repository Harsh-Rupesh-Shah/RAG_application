# Phase 3: Ingestion and chunking

Goal: find out which way of cutting documents into chunks gives the best search, and
learn when each method helps.

Phase 3 has three parts:

| Part | What | Status |
|---|---|---|
| 3A | Make the test harder, add tracking, record a new baseline | Done: baseline `20261203-121903-full-all` |
| 3B | Sentence-aware splitting with parsing clean-up, structure-aware chunking, semantic chunking | Done: structure-aware wins; semantic skipped (cost) |
| 3C | Parent-child and contextual chunking on the best split, then a full graded run | Run 5 graded: no proven gain over structure. Run 6 built, waiting for your run |

---

## 3A. A harder test and a way to track progress

### Why the test had to get harder

At the end of phase 2, search already found 92% of the evidence in the top 5 results,
and 100% in the top 20. With so little room above the current score, a better chunking
method could gain only a point or two, and one question equals about one point. We could
not tell a good method from an average one.

Real document collections are harder in one specific way: **many passages look alike**.
A company's policies, versions of a contract, or related laws repeat the same phrases
with small differences. Search then finds the right *kind* of rule from the wrong
document. So we added documents that are near twins of the ones we have.

### The three lookalike laws

| Document | doc_id | Twin of | Why it confuses search |
|---|---|---|---|
| EUDPR, Regulation (EU) 2018/1725 (60 pages) | `eudpr` | GDPR | The GDPR rewritten for EU institutions, often word for word, but with the European Data Protection Supervisor instead of national authorities, a child age of 13 instead of 16, and much smaller fines |
| Law Enforcement Directive (EU) 2016/680 (43 pages) | `led` | GDPR | Data protection for police work. Same 72-hour breach rule, but every controller needs a DPO, no fixed reply deadline, no fine amounts, no portability right |
| NIS2 Directive (EU) 2022/2555 (73 pages) | `nis2` | GDPR and AI Act | Cybersecurity law with its own incident deadlines (24 h, 72 h, one month) and fines "of a maximum of at least" EUR 10 million or 2% |

How they were obtained: EUR-Lex blocks scripts, but the EU Publications Office serves the
same official files by their CELEX number. The commands are in
[data-plan.md](data-plan.md#downloading-eu-law-with-a-script).

**No parser change was needed.** All three use the same EU layout as the AI Act and the
GDPR: `Article N` headings in sequence, and the header line
`... Official Journal of the European Union ...`, which `NOISE["eu"]` already removes.
The parser found exactly 101, 65 and 46 articles, matching the laws. NIS2's annexes
(I, II, III) became sections too.

The only code change was three new lines in `DOCUMENTS` in
[parse.py](../src/regassist/parse.py) (lines 32-39). The `short_name` given there
(`EUDPR`, `Law Enforcement Directive`, `NIS2 Directive`) is put in front of every chunk
before embedding, so it is the strongest hint search gets about which law a chunk belongs to.

Corpus after 3A (from `ingest --dry-run`):

| Document | Sections | Chunks |
|---|---|---|
| eu-ai-act | 127 | 406 |
| gdpr | 100 | 257 |
| dpdp | 47 | 65 |
| nist-ai-rmf | 28 | 67 |
| eudpr | 102 | 195 |
| led | 66 | 137 |
| nis2 | 50 | 185 |
| **total** | | **1,312** (was 795) |

The 795 old chunks keep the same text, so they keep the same id (the id is a hash of
model, size and text; see phase 1). Ingestion therefore embeds only the **517 new
chunks**. This is a small example of *incremental indexing*, which gets its own phase
later.

### 28 lookalike questions

File: [eval/questions_lookalike.json](../eval/questions_lookalike.json), set name
`lookalike`. Every question has one right answer in one law and a tempting wrong answer
in a twin law. Every quote was copied from the parsed text, and `evaluate --check`
confirms each one exists in a chunk.

| Type | Count | What it tests | Example |
|---|---|---|---|
| `lookalike` | 4 | The law is named; its twin says something different (kept as a control group) | "Under the EUDPR, from what age can a child consent?" (13; the GDPR says 16) |
| `situation` | 16 | The law is not named; who is acting decides it | "We are an EU agency and found a breach" (EUDPR and the EDPS, not the GDPR) |
| `false_premise` | 2 | The twin has the thing, this law does not | "Maximum fine in euros under the Law Enforcement Directive?" (none; Member States decide) |
| `compare` | 3 | Two laws needed at once | NIS2 first deadline (24 h) against the AI Act's serious incident deadline (15 days) |
| `calculation` | 1 | Work out a number from the right law's rule | NIS2 important entity, EUR 1 billion turnover: 1.4% = EUR 14 million |
| `unanswerable` | 2 | Not in the documents, though a twin has something close | Data portability under the Law Enforcement Directive (no such right) |

### Changes to the old questions

Adding laws can make an old question ambiguous: "How soon must a controller notify the
supervisory authority of a breach?" now has correct answers in the GDPR, the EUDPR and
the Law Enforcement Directive. Four general GDPR questions got "Under the GDPR," at the
start: `gdpr-breach-deadline`, `gdpr-response-time`, `gdpr-dpo`, `gdpr-automated`.
Nothing else changed.

Kept as they are, on purpose:
- Everyday and scenario questions ("a company", "a private hospital") already point to
  the GDPR, because the twins cover EU institutions and police.
- The three `ambiguous` questions (`which-max-fine`, `which-consent-age`,
  `which-after-breach`) list only the original laws in their reference answers. Those
  answers already allow "ask which law is meant". **Known limitation:** an answer that
  quotes the new laws instead may be graded partial.

### New measure: wrong-law rate

`wrong_law` in [evaluate.py](../src/regassist/evaluate.py) (lines 97-100): of the 5
results, the share that come from a document holding none of the evidence.

Example: an EUDPR question returns EUDPR, GDPR, GDPR, LED, EUDPR. The evidence is only in
the EUDPR, so 3 of 5 are from the wrong law: 0.6. **Lower is better.**

Why it matters: recall says whether the right chunk was found. Wrong-law rate says how
much confusing material came with it. The answer model reads all 5 results, and a GDPR
chunk next to an EUDPR chunk is exactly how "16 years" ends up in an answer about EU
institutions. Unanswerable questions have no evidence, so they get no score.

### New measure: words sent

`context_words` (line 195): the number of words in the 5 results, which is the text the
answer model reads. Phase 3 compares chunk sizes, and bigger chunks find more simply
because 5 big chunks hold more text, but they also cost more tokens. Every comparison
must therefore show recall **and** words sent. A method is better only if it finds more
for the same words, or the same for fewer words.

### Run labels

`--label "what changed"` is saved in the result file together with the list of documents.
Without it, `eval/results/` fills with dated files that no one can tell apart a week later.

### The experiment log

[experiments.py](../src/regassist/experiments.py) reads the saved result files. It calls
no API and no database.

```bash
uv run python -m regassist.experiments
```
rewrites [docs/experiments.md](experiments.md): one table row per run, with label, number
of documents and chunks, recall, all-found, MRR, recall@20, wrong law, words sent and PASS.
Runs made before phase 3 show `-` for values they did not measure. The first three runs of
phase 2 used a different file format and a judge that was later replaced, so they are left
out (the log says so).

```bash
uv run python -m regassist.experiments --compare OLD.json NEW.json
```
prints, for every group (all, each set, each question type), `old -> new` for every score,
then the questions that were **fixed** (`+`, failed before, pass now) and **broken** (`-`).
Retrieval runs are compared on "all evidence in the top 5", full runs also on "answer
passed".

This answers your question about how to see what works and when. The averages show *how
much* a method helped. The per-type rows show *in which situations* it helped. The fixed
and broken lists show the *exact questions*, which you can open in the result files to
see why.

A playbook (method, problem it solves, measured effect, cost, when to use it) will be
written in 3B, once there are results to put in it.

### Checks done (offline)

| Check | Result |
|---|---|
| `uv run pytest` | 27 passed (24 before, plus wrong-law, compare and log tests) |
| `uv run python -m regassist.evaluate --check` | 120 questions, every evidence quote found in the 1,312 chunks |
| `uv run python -m regassist.ingest --dry-run` | Table above |
| `uv run python -m regassist.experiments` | Log written with the 4 phase 2 runs |

### Your run: record the new baseline

Run these in order. Each step needs the one before it.

**1. Embed the new documents** (about 520 embeddings, within the free tier):
```bash
uv run python -m regassist.ingest
```
Expect the same parse table as the dry run. For the 4 old documents there is no
"embedded" line, because nothing is new. For `eudpr`, `led` and `nis2`, the line
`embedded N/195` (then `/137`, `/185`) counts up in steps of 20. It may pause on a 429
"too many requests" and continue on its own. It ends with
`done: 517 newly embedded, 1312 chunks stored`. If it stops with a daily quota message,
run it again later; finished batches are kept.

**2. Search scores for all 120 questions** (32 new question embeddings; the other 88 are
cached):
```bash
uv run python -m regassist.evaluate --retrieval-only --label "3A baseline: 7 laws, 300/50 section windows"
```
Expect a scorecard with a `wronglaw` column and a `set: lookalike` row, and the line
`Words sent to the answer model per question`. Expect lower scores than phase 2: that is
the point of the lookalike laws.

**3. Full graded run** (about 120 answers and up to 120 judge calls; cached where the
prompt did not change):
```bash
uv run python -m regassist.evaluate --label "3A baseline: 7 laws, 300/50 section windows"
```

**4. Update the log and see what the new laws broke:**
```bash
uv run python -m regassist.experiments
uv run python -m regassist.experiments --compare eval/results/20261129-155827-full-all.json eval/results/20261203-121903-full-all.json
```
The `broken` list shows which old questions now fail because a twin law crowds out the
right one.

Send me the outputs of steps 2 to 4. I will add the results and their explanation below.

### Results (search only, 2026-12-03)

Ingestion: 517 new chunks embedded in 491 s on the free tier, with eight 429 pauses
(the per-minute limit, hit every 40-100 chunks); nothing failed. Run file:
`eval/results/20261203-112238-retrieval-all.json`.

| | n | rec@5 | found | MRR@5 | rec@20 | wrong law | words sent |
|---|---|---|---|---|---|---|---|
| all | 120 | .93 | .89 | .85 | 1.00 | .13 | 1295 |
| old questions (basic + hard) | 92 | .91 | .86 | .84 | .99 | .15 | |
| lookalike set | 28 | .98 | .96 | .88 | 1.00 | .08 | 1256 |
| - law named (`lookalike`) | 14 | 1.00 | 1.00 | .96 | 1.00 | **.01** | |
| - law implied (`situation`) | 6 | 1.00 | 1.00 | **.68** | 1.00 | **.27** | |
| - two laws (`compare`) | 3 | .83 | .67 | 1.00 | 1.00 | .07 | |

Old questions, before and after adding the laws (`--compare` on the two search runs):
2 broken, 0 fixed. `multi-breach` and `which-consent-age` lost their DPDP evidence to
EUDPR chunks, and `which-after-breach` lost its DPDP evidence even from the top 20.
`cmp-dpo-gdpr-led` returned five Law Enforcement Directive chunks and no GDPR chunk.

What this shows:

1. **Naming the law makes search easy.** When the question says "Under the EUDPR", the
   chunk prefix `title: EUDPR, ...` matches it, and almost no wrong-law chunks come back
   (.01). This is the chunk header from phase 1 at work, a simple form of contextual
   chunking.
2. **Describing the situation is where search struggles.** "We are an EU agency..."
   still finds the evidence, but the GDPR twin often ranks first (MRR .68) and over a
   quarter of the results are from the wrong law. Example: `sit-eu-agency-breach`
   returned GDPR Art. 33, EUDPR Art. 92, EUDPR Art. 34, LED Art. 30, LED preamble. The
   evidence (Art. 34) is only third, and Art. 92 (operational data) ranks above it.
3. **Twins crowd out a second law.** Questions that need two laws lose the second one
   when a twin fills the free places.
4. `found` does not see points 2 and 3 when the evidence is still somewhere in the top 5.
   MRR and wrong law do, and the answer model reads all five chunks, so these matter
   for answers.

Decision rule check: `found` on the lookalike set is .96, above .9, so by the rule
below the test is still too easy, mainly because 14 of its 28 questions name the law.

**Change made:** 10 of the 14 law-naming questions were rewritten as situations, the way
users actually ask ("Hackers stole data from a police database..." instead of "Under the
Law Enforcement Directive..."). Their evidence is unchanged. They got new ids (`sit-...`)
so `--compare` does not treat a reworded question as the same one. Four named questions
stay as a control group: `la-eudpr-child-age`, `la-led-dpo`, `la-nis2-early-warning`,
`la-nis2-fine-essential`. Two reference answers were adjusted to fit the new wording
(`sit-eu-records-lookup`, `sit-small-cloud-startup`). The search run above is kept as the
record of the first version; the run after the rewrite is the baseline for 3B.

### Results after the rewrite (search only)

Run file: `eval/results/20261203-115023-retrieval-all.json`.

| Lookalike questions | n | found | MRR@5 | wrong law |
|---|---|---|---|---|
| Situation, before rewrite | 6 | 1.00 | .68 | .27 |
| Situation, after rewrite | 16 | 1.00 | .85 | .23 |
| Law named (control) | 4 | 1.00 | 1.00 | .05 |
| Whole lookalike set | 28 | .96 → .96 | .88 → .88 | .08 → .15 |

`found` did not move. Rewording can change *which law ranks first*, but the right article
still reaches the top 5 every time. The lookalike laws cause **crowding** (wrong-law
results doubled, the right article is often 2nd or 3rd), not **misses**.

### Decision rule for 3B (revised)

The first rule said: if `found` on the lookalike set stays above about 0.9, make the test
harder. It stayed at .96. We changed the rule instead of rewording questions again,
because rewording until a number drops is tuning the test to the result. `found` is
simply the wrong measure for that set.

| Question group | Judge a chunking method by | Why |
|---|---|---|
| Lookalike set (28) | **MRR@5 and wrong-law rate** | Crowding is the problem there; finding is not |
| Old questions (92) | **found and recall@5** | 12 questions still miss evidence; `multi` finds only .43 |
| Every run | **words sent** | Bigger chunks find more just by carrying more text |
| Full graded runs | **PASS, and the fixed/broken lists** | Search scores only matter if answers improve |

The search run `20261203-115023` is the 3B baseline for search scores; the full run below
is the baseline for answers.

### Results: full graded baseline (2026-12-03)

Command: `uv run python -m regassist.evaluate --label "3A baseline v2: lookalike questions as situations"`.
Run file: `eval/results/20261203-121903-full-all.json`. Compared with the phase 2 full run
(`20261129-155827-full-all.json`) using `--compare`.

| | n | found | MRR@5 | wrong law | correct | faithful | PASS |
|---|---|---|---|---|---|---|---|
| all, phase 2 (4 laws) | 92 | .89 | .86 | - | | | .83 |
| all, now (7 laws) | 120 | .89 | .85 | .15 | .81 | .95 | **.72** |
| basic | 49 | .88 | .82 | .10 | .92 | .97 | .88 (was .92) |
| hard | 43 | .84 | .87 | .21 | .77 | .96 | .70 (was .72) |
| lookalike | 28 | .96 | .88 | .15 | .68 | .87 | **.50** |
| - situation | 16 | 1.00 | .85 | .23 | .69 | .90 | .50 |
| - law named | 4 | 1.00 | 1.00 | .05 | .75 | 1.00 | .50 |

Other numbers: words sent 1,289 per question, 2,069 tokens in and 168 out per answer,
valid citations 100/101, 5 refusals of answerable questions, median answer time 1.6 s.

PASS fell from .83 to .72. Most of the drop is the new set (14 of 28 fail); the old
questions lost 5 and gained 2.

**Old questions, broken by the new laws (5):** `gdpr-child-age`, `gdpr-automated`,
`every-delete`, `except-automated`, `which-consent-age`. **Fixed (2):** `case-hospital-dpo`,
`false-14-days`.

All 5 broken questions have something in common. In phase 2, their top 5 were (almost)
all GDPR. Now 1 to 3 of the 5 places are EUDPR chunks, the EUDPR copy of the same
article. Those places used to hold **the rest of the GDPR article**: the parental consent
sentence of Art. 8 (`gdpr-child-age`), the "authorised by law, with safeguards" exception
of Art. 22(2)(b) (`gdpr-automated`, `except-automated`), and the DPDP rule
(`which-consent-age`). The answers are not wrong; they are **incomplete**.

**Did wrong-law chunks lead to wrong-law answers? No.** All 14 failed lookalike answers
name and quote the right law. Not one says 16 for the EUDPR or quotes the GDPR fine for an
EU institution. The answer model reads the chunk headers (`title: EUDPR, ...`) and ignores
the twin. Wrong-law rate is almost the same for passed and failed answers (.15 against
.16 on the lookalike set, .14 against .18 overall).

Why the 14 lookalike answers failed:

| Reason | Questions | Count |
|---|---|---|
| Answer incomplete: a condition or exception from the same article is missing | `la-eudpr-child-age`, `sit-eu-institution-fine`, `sit-eu-agency-breach`, `sit-eu-commission-complaint`, `la-nis2-early-warning`, `sit-board-cyber-duties`, `sit-police-it-logs`, `sit-police-restricted-access`, `cmp-nis2-gdpr-double-fine` | 9 |
| Wrong reading of the right text (`shall` read as `should`; an exhaustive list read as incomplete) | `sit-eu-records-lookup`, `sit-small-cloud-startup` | 2 |
| False premise answered with "I don't know" instead of "the law sets no number" | `la-led-response-days`, `la-led-fine-amount` | 2 |
| Second law not found, so the model refused | `cmp-dpo-gdpr-led` (5 LED chunks, no GDPR) | 1 |

What this shows:

1. **The twin's harm is displacement, not confusion.** A twin chunk takes a top-5 place
   that should have held the next part of the right article. 12 of the 19 failures
   above (the 9 incomplete lookalike answers, plus `gdpr-child-age`, `gdpr-automated` and
   `except-automated`) miss a piece of an article whose first chunk *was* found.
2. **Chunks are smaller than the unit of meaning.** A rule and its exceptions sit in one
   article, but our 300-word windows cut it in two, and only one half wins a place. This
   is the problem structure-aware chunking (E, run 3) and parent-child chunking (F, 3C)
   are designed for: keep or return the whole article.

   **Correction (found while building run 3):** this point was mostly wrong. In 10 of those 12
   questions the evidence article was already **one complete chunk** in the baseline, so the
   answer model had the rule and its exception and still left the exception out. That is an
   answer problem (incomplete answers), not a chunking problem. Only 2 of the 12 had their
   article split: `sit-eu-institution-fine` (EUDPR Art. 66, 3 chunks) and `la-nis2-early-warning`
   (NIS2 Art. 23, 5 chunks). See run 3 below.
3. Two failures are answer-prompt problems (false premise answered as "I don't know"),
   not chunking problems. Chunking cannot fix them; they are noted for the prompt work
   in a later phase.

What to watch in 3B: PASS on the five broken questions above, and the "incomplete" row.
If a chunking method returns whole articles, those should be fixed.

---

## 3B. Comparing ways to cut the text

### The concept: what chunking is and why it decides so much

Search cannot compare a question with a whole law. It compares the question with **pieces**
of the law, called chunks. Each chunk is turned into one vector (768 numbers that stand for
its meaning), and search returns the 5 chunks whose vectors are closest to the question's.

So a chunk is the smallest thing search can find, and the 5 chunks are **all** the answer
model ever reads. How we cut the text therefore decides two things:

1. **What can be found.** One vector has to stand for everything in its chunk.
   - A chunk that is **too big** mixes several ideas. Its vector is an average of all of
     them and matches none of them strongly. It also costs more tokens to send.
   - A chunk that is **too small** loses its context. "Unless the processing is necessary
     for a contract" means nothing without the rule it is an exception to.
2. **What the answer model sees.** If a rule sits in one chunk and its exception in another,
   and only one of them reaches the top 5, the answer is incomplete. This is exactly what
   3A found: 12 of 19 failures miss a piece of an article whose first chunk *was* found.

There is no size that is right for everything. Chunking strategies are different answers to
the question "where should the cuts go?".

### The strategies we compare

| Letter | Strategy | Where it cuts | Good at | Weak at | Extra cost | Run |
|---|---|---|---|---|---|---|
| A | Fixed-size windows (our baseline) | Every 300 words, 50 words overlap, never across a section | Simple, predictable size | Cuts mid-sentence (67% of our chunks end mid-sentence) | None | 1 (3A) |
| C | Sentence-aware | Only between sentences or list items | No broken sentences | Still ignores the law's structure | None | 2 |
| D | Parsing clean-up and labels | (Not a cut; it cleans the text before cutting) | Removes noise, exact recital citations | Rules are specific to each document layout | None | 2 |
| E | Structure-aware | At the law's own units: article, paragraph, point | Keeps a rule and its exceptions together | Units vary a lot in size | None | 3 |
| G | Semantic | Where the meaning of neighbouring sentences changes | Works on text without structure | Needs an embedding per sentence; laws change topic inside one article | Many embeddings | 4 |
| F | Parent-child | Search small pieces, send their whole article | Precise search *and* full context | Sends more words | More tokens per answer | 5 (3C) |
| H | Contextual | Any cut, plus a short model-written note on where the chunk sits | Chunks that make sense alone | One model call per chunk | ~1,600 calls | 6 (3C) |

B (fixed size, ignoring sections) was dropped: our baseline already never crosses a
section, so B would only be worse. C and D are run together to save embedding quota.

### How the comparison stays fair

- **Same questions, same embedding model, same top 5, same prompt** in every run.
- **Words sent** is reported for every run. Smaller chunks send fewer words; a method is
  only better if it finds more for the same words, or the same for fewer.
- **Judged by the rule from 3A:** lookalike set by MRR@5 and wrong-law rate, old questions
  by found and recall@5.
- **One honest caveat for run 2:** it changes two things at once (sentence cuts and the
  clean-up). If it helps, we will not know which half helped. We accepted this to save
  quota, and the per-question lists from `--compare` usually show which change mattered.

### Keeping strategies side by side

Every strategy is stored in **its own MongoDB collection**:

| Collection | Strategy | Made by |
|---|---|---|
| `chunks` | `window`, the baseline | `regassist.ingest` (phase 1, unchanged) |
| `chunks_sentence` | `sentence`, run 2 | `regassist.strategies.ingest --strategy sentence` (new) |

Why separate collections:
- **Phase 1 stays untouched.** Chat and the phase 1 ingest keep using `chunks` exactly as
  before. Phase 3 code lives in new files and only *calls* phase 1 functions.
- **Switching is instant.** The evaluation picks a collection with `--strategy`; nothing is
  deleted or re-embedded to go back to an earlier strategy.

The other common design is one collection with a `strategy` field and a **metadata
filter** in the search ("only chunks where strategy = sentence"). That is the standard way
to keep many document groups in one index, and we will use filters in phase 4. Here it
would have meant changing phase 1 code and rebuilding the baseline index.

**Limit to remember:** each collection needs its own vector index, and the free Atlas
cluster allows only 3 search indexes. `chunks` and `chunks_sentence` use 2. Before run 4
we will delete the index of the losing strategy (its data can stay).

### Not paying twice for the same chunk

A chunk's id is a fingerprint (SHA-256 hash) of the model, the vector size and the exact
text that is embedded (phase 1). This is called *content addressing*: the id comes from the
content, so **the same text always gets the same id**, in any collection.

Some chunks come out the same under both strategies, for example a short article with no
footnotes or headings. Before embedding, `copy_known_vectors` looks for each id in the
other `chunks*` collections and copies the stored vector. For run 2 that is **270 of 1,636
chunks** that cost no quota. A test checks that the new code gives the same id as phase 1
for the same text, because if the two ever drifted apart, nothing would be reused.

### Run 2, part 1: parsing clean-up (D)

Three problems listed as "known weaknesses" in phase 1 are fixed, for the EU texts:

**1. Footnotes removed.** Official Journal pages end with footnotes such as
`(1) OJ C 517, 22.12.2021, p. 56.` They were mixed into the text, and they look exactly like
recitals, which also start with `(1)`, `(2)`. The rule in `drop_footnotes` treats a block of
numbered lines as footnotes only if all three hold:
- it runs without a gap to the end of the page (footnotes are printed at the bottom);
- its first number is 1 (some laws restart on each page) or follows the last footnote
  (others count through the whole law);
- that first number appears earlier on the page as a marker, as in "Committee (1),".

Result: 337 footnote lines removed across the 5 EU texts, and every one removed is a
reference (OJ, Regulation, Directive, Position of the Parliament...). Nothing else was
removed.

**2. Recitals labelled.** A recital is a numbered paragraph before the articles explaining
*why* the law exists. It is not binding. Phase 1 put all recitals into one section called
"Preamble", so a citation said "Preamble, page 12". Now each recital is its own section:
"Recital 93". This matters for two reasons:
- **Citations become exact**, like articles.
- **The label goes into every chunk's header** (`title: EU AI Act, Recital 93 | text: ...`),
  so search and the answer model can tell an explanation from a binding rule. In phase 2,
  recital wording caused two wrong passes (`ai-workplace-notice`, `multi-hiring`).

Safety check: the recitals must run 1, 2, 3... without a gap, and their count must match the
law: AI Act 180, GDPR 173, EUDPR 89, Law Enforcement Directive 107, NIS2 144. If footnote
removal ever swallowed a recital, the count would be wrong and the run stops before any
quota is spent, just like the article count check from phase 1.

**3. Chapter headings removed.** "CHAPTER II / PROHIBITED AI PRACTICES" used to sit at the
end of Article 4 (AI literacy), so a chunk about literacy also mentioned prohibited
practices. 223 heading lines were removed, 18 of them in the DPDP Act (this step also runs on
Indian law). A heading is only removed from the last 6 lines
of a section, so a line that merely says "Section 2" inside a text is never touched.

### Run 2, part 2: sentence-aware splitting (C)

The phase 1 windows count 300 words and cut, wherever that lands. Run 2 cuts in two steps:

**Step 1: split the section into units.** A unit is a sentence or a list item. There is a cut
after a word ending in `.`, `;` or `:` when the next word can open a new unit: a capital
letter, a point like `(a)` or `(12)`, a paragraph number like `2.`, an opening quote or a
bullet. Exceptions:
- abbreviations such as `p.`, `No.`, `e.g.`, `i.e.` do not end a sentence;
- a number like `1.` at the start of a unit is a paragraph number, not an ending.

Example: `1. The controller shall notify: (a) the authority; (b) the person.` gives three
units: `1. The controller shall notify:` / `(a) the authority;` / `(b) the person.`
Legal lists end their items with `;`, which is why `;` and `:` count as endings.

**Step 2: pack units into chunks.** Units are added to a chunk until the next one would take
it over 300 words. The next chunk starts with the **last whole sentences** of the previous
one that fit in 50 words, so the overlap is made of complete sentences instead of a
half-sentence. A single unit over 300 words (a long list or table without full stops) falls
back to normal word windows, so nothing is lost.

Example from GDPR Art. 37 (designation of a DPO):

| | How the chunk ends |
|---|---|
| Window (baseline) | `...fulfil the tasks on the basis of\na` |
| Sentence (run 2) | `...the ability to fulfil the tasks referred to in Article 39.` |

That broken baseline chunk is the one behind the phase 2 failure `case-hospital-dpo`, where the
model finished the sentence from memory.

### Run 2 in numbers (from the dry run, offline)

| | Window (baseline) | Sentence + clean-up (run 2) |
|---|---|---|
| Chunks | 1,312 | 1,636 |
| Chunks ending mid-sentence | 876 (67%) | 19 (1%) |
| Average words per chunk | 241 | 173 |
| Total words stored (with overlap) | 316,168 | 282,611 |
| Chunks in one big "Preamble" | 432 | 6 |
| Recital chunks | 0 | 747 |
| Evidence quotes cut in two | 0 | 0 |
| Need embedding | | about 1,366 (270 copied) |

Why there are **more but smaller** chunks: each recital is now its own section, and a chunk
never crosses a section, so short recitals become short chunks. The total text is smaller
because footnotes and headings are gone and the overlap is now whole sentences.

**What this means for the scores.** Smaller chunks send fewer words per question, which is
cheaper. But a smaller chunk holds less of an article, so the "rule in one chunk, exception
in the next" problem from 3A could get *worse*. Sentence cuts fix broken sentences, not
broken articles; that is run 3's job.

What I expect, as a guess to check against the numbers:
- `case-hospital-dpo`-type failures (broken sentences) should go away.
- Questions where recitals crowded out articles may improve, because recitals are labelled.
- Old questions needing a long article may get slightly worse, because chunks are smaller.

### When a strategy cuts an evidence quote in two

Evidence is stored as quotes, not chunk ids (phase 2), so it survives any re-cutting. But a
strategy can cut through a quote, and then no single chunk contains it.
- For the **baseline**, a missing quote still stops the run: it means the question itself is
  wrong.
- For **other strategies**, the run continues, lists those quotes, and counts them as misses.
  A strategy that breaks evidence apart deserves the lower score.

For run 2 the list is empty.

### Files

All phase 3 chunking code is in one folder, with one sub-folder per method, so each
method can be read on its own and the phase 1 files stay untouched:

```
src/regassist/strategies/
├── __init__.py        the list of strategies, and building the chunks of one
├── cleanup.py         parsing clean-up (method D), shared by every new method
├── ingest.py          stores one strategy in its own collection
└── sentence/          run 2: sentence-aware chunking (method C)
    ├── __init__.py    what the method is
    └── splitter.py    its code
```

Later runs add their own folder next to `sentence/` (`structure/` for run 3, then `semantic/`, ...).

| File | New or changed | What |
|---|---|---|
| [strategies/\_\_init\_\_.py](../src/regassist/strategies/__init__.py) | New | The list of strategies; builds chunks with the phase 1 id rule; collection names |
| [strategies/cleanup.py](../src/regassist/strategies/cleanup.py) | New | Footnotes, recitals, headings (method D), shared by every new method |
| [strategies/sentence/](../src/regassist/strategies/sentence/) | New | Run 2 (method C): `__init__.py` describes it, `splitter.py` has sentence units and sentence windows |
| [strategies/structure/](../src/regassist/strategies/structure/) | New (run 3) | Run 3 (method E): paragraphs, points, packing; see run 3 below |
| [strategies/ingest.py](../src/regassist/strategies/ingest.py) | New | Stores one strategy in `chunks_<strategy>`; copies known vectors, then calls phase 1's `store_document` and `ensure_vector_index` unchanged |
| [evaluate.py](../src/regassist/evaluate.py) | Changed (phase 2 file) | `--strategy` picks the collection; split quotes count as misses (`missing_quotes`); the strategy is saved in the result file |
| [experiments.py](../src/regassist/experiments.py) | Changed | New *Strategy* column in the log (older runs show `window`) |
| [tests/test_strategies.py](../tests/test_strategies.py) | New | 7 tests, listed below |
| `parse.py`, `chunk.py`, `ingest.py`, `store.py`, `chat.py` | **Unchanged** | Phase 1 code |

Tests in `test_strategies.py`:

| Test | Protects |
|---|---|
| Footnotes go, lookalike recitals stay | Recitals are never removed as footnotes |
| Recitals in sequence only | An inline "(1)" or an out-of-order number does not start a recital |
| Trailing chapter heading removed | Headings leave the previous article |
| Units end at sentences and list items, not abbreviations | The cut rules above, including "p. 5." and "1." |
| Sentence windows | Every chunk ends a sentence, stays within the size, overlaps by a whole sentence and loses no text; long units fall back to windows |
| Same text, same id as phase 1 | Vector reuse keeps working |
| Vectors copied, not embedded | Only from `chunks*` collections, never twice |

### Checks done (offline)

| Check | Result |
|---|---|
| `uv run pytest` | 34 passed (27 before, plus 7 new) |
| `uv run python -m regassist.strategies.ingest --strategy sentence --dry-run` | 1,636 chunks; 270 identical to baseline chunks |
| `uv run python -m regassist.evaluate --check --strategy sentence` | 120 questions, no split quotes |
| `uv run python -m regassist.evaluate --check` and `regassist.ingest --dry-run` | Baseline unchanged: 1,312 chunks |

### Your run: run 2

**1. Embed the sentence chunks** (about 1,366 embeddings, roughly 20-25 minutes on the free
tier, with pauses):
```bash
uv run python -m regassist.strategies.ingest --strategy sentence
```
Expect the dry-run table, then for each document `embedded N/M` counting up in steps of 20,
with occasional 429 pauses that continue on their own. At the end, `Created vector_index,
waiting for it to become queryable` (for the new collection), then
`done: about 1366 newly embedded, 270 vectors copied, 1636 chunks in chunks_sentence`.
If it stops on the daily quota, run the same command again later: finished batches are
kept. The baseline collection `chunks` is not touched.

**2. Search scores** (all 120 question vectors are cached, so no embedding quota):
```bash
uv run python -m regassist.evaluate --retrieval-only --strategy sentence --label "3B run 2: sentence-aware + clean-up"
```

**3. Update the log and compare with the 3A search baseline** (the second file is picked
automatically as the newest search run):
```bash
uv run python -m regassist.experiments
uv run python -m regassist.experiments --compare eval/results/20261203-115023-retrieval-all.json "$(ls -t eval/results/*-retrieval-all.json | head -1)"
```

Send me the outputs of steps 1 to 3. The full graded run (answers and judge) waits until 3B
has a winner, to save quota.

### Run 2 ingestion, day 1 (2026-12-03)

The run stopped on the daily quota after embedding 999 chunks: all of eu-ai-act, gdpr, dpdp,
nist-ai-rmf and eudpr, and the first 20 of led. Everything embedded was saved; the
baseline collection was not touched.

- **Vector copying works.** Each document embedded fewer chunks than it has (eu-ai-act 420 of
  474, gdpr 288 of 342, dpdp 35 of 65, nist-ai-rmf 56 of 67, eudpr 180 of 238). The difference
  was copied from the baseline collection at no cost.
- **The free tier counts every text as one request, not every call.** The error names the
  limit, `embed_content_free_tier_requests, limit: 1000`, and it was reached after 999 texts
  sent in about 50 calls of 20. Batching saves time, not quota. The 429 pauses came about every
  100 texts, which fits the limit of 100 per minute.
- **Planning rule:** the free tier embeds at most **1,000 new chunks a day**. Every new strategy
  in 3B and 3C needs about 1,000 to 1,500, so each takes 1 to 2 days, minus what can be copied.
  The dry run's "identical to a baseline chunk" line tells how many are free.

Day 2: run the same command again after midnight Pacific time. About 360 chunks are left
(led and nis2), then the index is created.

### Run 2 ingestion, day 2 (2026-12-05)

The same command, run again after the quota reset, finished the job in 226 s: led 131 and
nis2 236 newly embedded, 22 vectors copied, then `vector_index` was created on
`chunks_sentence`. The five documents finished on day 1 printed no `embedded` line: their
chunks were already stored, so nothing was redone.

Totals over both days: 999 + 367 = **1,366 embedded** and **270 copied**, exactly the dry run's
prediction. Atlas now uses 2 of its 3 free search indexes.

### Results: run 2, search only (2026-12-05)

Run file: `eval/results/20261205-164853-retrieval-all.json`, compared with the 3A search
baseline `20261203-115023-retrieval-all.json`.

| Questions | Measure (our rule) | Baseline | Run 2 | Verdict |
|---|---|---|---|---|
| Old (92) | found | .86 | .88 | slightly better |
| Old (92) | recall@5 | .91 | .92 | same |
| Lookalike (28) | MRR@5 | .88 | **.80** | worse |
| Lookalike (28) | wrong law | .15 | .16 | same |
| All (120) | words sent | 1,289 | **1,091** | 15% cheaper |
| All (120) | MRR@5 | .85 | **.79** | worse |

All evidence in the top 5: fixed 3 (`ai-workplace-notice`, `multi-breach`, `false-nist-fines`),
broken 2 (`every-face-boss`, `except-emotion`). A net gain of one question is within noise.
Groups that improved: `multi` found .43 to .57, `false_premise` .71 to .86.

**Finding: the evidence is still found, but recitals now rank above it.**
MRR fell on 21 questions and rose on 7. In 18 of the 21, a **recital** sits above the evidence:

| | Baseline | Run 2 |
|---|---|---|
| Questions whose first result is a recital | 8 of 106 | **24 of 106** |
| Share of recitals among all top-5 results | 22% | **31%** |

Examples: for `gdpr-response-time`, `every-copy-wait`, `false-30-days`, `messy-breach-hrs` and
`calc-72-hours` the first result is now GDPR Recital 59 or 85, and the article is second.
`except-emotion` and `every-face-boss` lost their evidence (AI Act Art. 5) to four or five
recitals (18, 43, 44, 57, 63) that explain emotion recognition.

Why this happens:
- In the baseline, recitals were cut as 300-word windows across one long "Preamble", so each
  chunk mixed two or three recitals. Its vector was an average of several topics, and matched
  any single question only weakly.
- In run 2, each recital is its own chunk about **one** point, written in plain language. That
  is close to how people ask questions, so its vector matches strongly, often more strongly
  than the article, which is written in dense legal form.
- The label "Recital 85" in the chunk header does not stop this. An embedding captures meaning,
  not authority: it has no idea that a recital is less binding than an article.

**The general lesson: making chunks more focused makes them easier to find, including the
chunks you would rather not find first.** A clean-up that is right for citations (each recital
named) changed ranking in a way nobody intended. This is why every change is measured.

What this means:
1. Run 2 changed two things, and the data separates them: the ranking loss comes from
   **splitting recitals** (clean-up, D), not from sentence cuts (C). Sentence cuts did their
   job: 1% of chunks end mid-sentence instead of 67%, with the same recall.
2. Run 2 is **not a clear winner**: same evidence found, 15% fewer words, but worse ranking.
3. Recitals ranking first is not always wrong, since they often state the same rule (GDPR
   Recital 85 also says 72 hours). It is a risk because they are not binding and may add
   conditions the article does not have, which is how `ai-workplace-notice` failed in phase 2.
4. The proper fixes come later and are noted for them: a **metadata filter or boost** for
   articles over recitals (phase 4), or a **reranker** that judges which passage actually
   answers (phase 5). Run 3 keeps the same clean-up, so run 3 against run 2 measures
   structure-aware cutting alone.

---

### Run 3: structure-aware chunking (E)

#### The concept

Every chunking method so far counts words and then decides where to cut. Structure-aware
chunking does the opposite: it **cuts where the author of the document starts a new unit**.
Laws are written in a strict hierarchy:

```
Article 5  Prohibited AI practices          <- section
  1. The following AI practices shall be prohibited:   <- paragraph (its opening words)
     (a) the placing on the market ... ;    <- point
     (b) ... ;
  2. The use of 'real-time' remote biometric identification ...   <- next paragraph
```

Each unit is written to be read as a whole: a paragraph states one rule, a point one case of
it. Cutting between units means no chunk starts in the middle of a rule. The same idea works
on any structured text: headings and lists in a manual, clauses in a contract, sections in a
policy, functions in code.

#### How run 3 cuts (`strategies/structure/`)

1. **A whole section (article, recital, annex) is one chunk if it fits in 300 words.**
   Same limit as runs 1 and 2, so words sent stay comparable.
2. **Otherwise, whole numbered paragraphs are packed together** up to 300 words. Paragraph
   numbers must run in sequence (1., 2., 3.), so a line that happens to start with "5." does
   not cut. Indian sub-sections `(1)`, `(2)` and EU definitions `(1)`, `(2)` count as
   paragraphs too, with their own sequence.
3. **A paragraph too long on its own is split at its points** `(a)`, `(b)`, and every piece
   **starts with the paragraph's opening words** (when they are under 60 words). AI Act
   Art. 5 becomes 7 chunks, and each point chunk begins with "Article 5 Prohibited AI
   practices 1. The following AI practices shall be prohibited:", so a chunk holding point (f)
   still says that (f) is a *prohibited* practice. This repetition is a small form of the
   context-adding idea that contextual chunking (H, run 6) takes much further.
4. **Anything still too long falls back to sentence windows** (run 2's method).

No overlap: each cut falls between two units, so there is no sentence to repair.

#### Run 3 in numbers (dry run, offline)

| | Window (1) | Sentence (2) | Structure (3) |
|---|---|---|---|
| Chunks | 1,312 | 1,636 | 1,673 |
| Average words per chunk | 241 | 173 | 164 |
| Total words stored | 316,168 | 282,611 | 274,183 |
| Articles in one chunk | 260 of 424 | 263 of 424 | 263 of 424 |
| Chunks ending mid-sentence | 876 | 19 | 29 |
| Evidence quotes cut in two | 0 | 0 | 0 |
| Need embedding | | 1,366 | **426** (1,247 identical to sentence chunks) |

The 29 "mid-sentence" endings are list points ending in "; or" and similar, which is where the
law itself ends the unit.

**Run 3 only differs from run 2 on long sections.** A section of 300 words or less is one chunk
in both, with the same text, so it gets the same id. That is why 1,247 vectors are copied and
only 426 are new: this run fits in one day's quota. It also means run 3 against run 2 is a
clean test of one thing, how long sections are cut, on the 161 articles (and the long
annexes and recitals) over 300 words.

#### What to expect, after the correction above

The 3A claim that most incomplete answers came from articles split across chunks was checked
and is mostly wrong (see the correction in 3A). Only 2 of those 12 questions had their article
split, so **run 3 can fix at most 2 of them**. The other 10 need a better answer prompt,
which no chunking can provide.

Where run 3 could help:
- long articles whose rule and exception sit in different paragraphs, e.g. NIS2 Art. 23 (the
  24-hour, 72-hour and one-month deadlines) and EUDPR Art. 66 (fines);
- list questions (`aggregate`, `list-prohibited`): each point chunk now names its list;
- MRR, if paragraph-sized chunks match questions more sharply than sentence-packed ones.

Where it cannot help: the recital problem from run 2. Recitals are short sections, so they
are cut exactly as in run 2.

#### Lesson: check a diagnosis before building on it

The 3A conclusion sounded right and matched the plan, so it was easy to accept. Counting the
chunks of each evidence article took one short script and showed it was mostly wrong. In
RAG work it is common to blame retrieval for what is really a generation problem, or the
reverse. The evaluation keeps the two apart (phase 2), and each claim about a cause should
be checked against the saved results before building on it.

#### Tests added (in `tests/test_strategies.py`)

| Test | Protects |
|---|---|
| Paragraphs cut at numbers in sequence and keep the heading | A stray "5." does not cut; "(1)" has its own sequence; the heading stays with paragraph 1 |
| A short section stays whole; a paragraph that fits is never split | Rules 1 and 2 above |
| A long paragraph splits at points, each led by its opening words | Rule 3 above |

While writing these tests, an endless loop was found. With a chunk size smaller than the
50-word overlap, the word windows stepped backwards forever. Real chunks never got that
small, but the overlap is now capped at half the available size so it cannot happen.

The dry run now reports how many chunks are identical to **each** stored strategy, not only
to the baseline. It first said 260, but vectors are copied from every stored strategy, so the
real number is 1,247 and only 426 need embedding.

#### Checks done (offline)

| Check | Result |
|---|---|
| `uv run pytest` | 37 passed (34 before, plus 3) |
| `uv run python -m regassist.strategies.ingest --strategy structure --dry-run` | 1,673 chunks; 426 to embed |
| `uv run python -m regassist.evaluate --check --strategy structure` | 120 questions, no split quotes |
| Every word of every cleaned section appears in its chunks | Nothing lost (checked by a script) |

#### Your run: run 3

**1. Embed** (about 426 new chunks, within one day's quota, roughly 5 minutes):
```bash
uv run python -m regassist.strategies.ingest --strategy structure
```
Expect per document a few `embedded N/M` lines (most chunks are copied), then
`Created vector_index, waiting for it to become queryable`, then
`done: 426 newly embedded, 1247 vectors copied, 1673 chunks in chunks_structure`.
Atlas then uses all 3 free search indexes.

**2. Search scores:**
```bash
uv run python -m regassist.evaluate --retrieval-only --strategy structure --label "3B run 3: structure-aware"
```

**3. Log, and compare with run 2** (sentence, the same clean-up, so the difference is the
cutting alone):
```bash
uv run python -m regassist.experiments
uv run python -m regassist.experiments --compare eval/results/20261205-164853-retrieval-all.json "$(ls -t eval/results/*-retrieval-all.json | head -1)"
```

#### Results: run 3, search only (2026-12-05)

Ingestion: 426 newly embedded, 1,247 vectors copied, 303 s, exactly as the dry run said. Atlas
now uses all 3 free search indexes. Run file: `eval/results/20261205-170733-retrieval-all.json`.

**3B so far, by the rule from 3A:**

| Questions | Measure | Window (1) | Sentence (2) | Structure (3) |
|---|---|---|---|---|
| Old (92) | found | .86 | .88 | **.89** |
| Old (92) | recall@5 | .91 | .92 | **.93** |
| Lookalike (28) | MRR@5 | **.88** | .80 | .80 |
| Lookalike (28) | wrong law | **.15** | .16 | .16 |
| All (120) | words sent | 1,289 | 1,091 | **1,037** |
| All (120) | MRR@5 | **.85** | .79 | .79 |

Run 3 against run 2 (same clean-up, so the difference is how long sections are cut): equal or
better on every measure, with 5% fewer words. All evidence in the top 5: fixed 2, broken 1.

- **Fixed: `every-face-boss` and `except-emotion`**, the two questions run 2 broke. Their
  evidence is AI Act Art. 5(1)(f), emotion recognition at work. In run 3 that point is its own
  chunk led by "The following AI practices shall be prohibited:", so it is clearly about a
  *prohibition* and climbs back into the top 5 (rank 4) past the recitals.
- **Broken: `case-exam-ai`** ("AI that watches students during tests"). The evidence is in
  Annex III, point 3 (education). An Art. 5 point about emotion recognition in schools now
  takes its place at rank 2. Both are about AI in education, and the sharper Art. 5 chunk wins.
- **The two questions whose articles really were split in 3A** (`sit-eu-institution-fine`,
  `la-nis2-early-warning`) already found their evidence first. Run 3 sends more of the article:
  4 of the 5 results for `la-nis2-early-warning` are now NIS2 Art. 23 (24 hours, 72 hours,
  one month). Whether the answer improves needs a graded run.
- **Recitals still rank first as often** (25 questions, 24 in run 2), as predicted: they are
  short sections, cut the same way in both runs.

**Lesson:** where the document has real structure, the author's own boundaries make better
chunks than a word count. A list item that carries its list's opening words is easier to
find and easier to read.

**Leader of 3B: structure-aware (run 3).** Against the baseline it finds slightly more with
20% fewer words, but ranks worse, because of the recital split from the shared clean-up,
not because of the cutting.

#### Run 4 (semantic) and its cost

Semantic chunking embeds every sentence, then cuts where neighbouring sentences stop being
similar. Counted on our corpus:

| Scope | Sentence embeddings | Days of free quota |
|---|---|---|
| Every section | 8,292 | about 8 |
| Only the 252 sections over 300 words (short ones stay whole, as in runs 2 and 3) | 4,688 | about 5 |

Plus the new chunks themselves. Laws already mark every change of topic with numbered
paragraphs and points, which run 3 uses for free, so the expected gain is small for a large
cost. Semantic chunking is built for text *without* such marks (emails, transcripts, web pages).

**Decision (2026-12-05): run 4 skipped.** About 5 days of free quota for a method whose job,
finding where the topic changes, the law's own paragraph numbers already do. Semantic
chunking stays in the playbook as the method for text without structure.

### 3B result

**Structure-aware chunking (run 3) is the split that 3C builds on.** Sentence-aware (run 2)
is kept in the database for vector copying, but is no longer a candidate.

What 3B taught, in one line each:
- Cutting mid-sentence (67% of baseline chunks) can be removed for free, without losing recall.
- Smaller, more focused chunks are easier to find, including ones you do not want first:
  separate recitals now outrank articles (MRR .85 to .79).
- Cutting at the document's own units beats counting words, where the document has units.
- Check a diagnosis against the saved results before building on it (the 3A correction).
- Know the cost before choosing a method: semantic chunking would have cost about 5 days.

---

## 3C. Building on the best split

3C keeps structure-aware chunking (run 3) and adds methods that change what happens
**around** the chunks: what is sent to the answer model (parent-child) and what is embedded
with each chunk (contextual).

### Run 5: parent-child retrieval (F)

#### The concept: search small, read big

There is a tension in every RAG system:
- **For searching, small chunks are better.** One vector stands for one focused meaning, so it
  matches a question sharply.
- **For answering, big chunks are better.** A rule arrives with its conditions, exceptions and
  definitions, and the answer model does not have to guess what was cut off.

Parent-child retrieval resolves this by using **two sizes at once**. The small "child" chunks
are embedded and searched. Each child knows its "parent", a bigger piece of text around it.
After the search, the answer model gets the **parents** of the best children, not the children.

```
question -> search children (small, precise) -> child hits -> their parents (big, complete) -> answer model
```

Other names for the same idea: small-to-big retrieval, auto-merging retrieval, sentence-window
retrieval (where the parent is the few sentences around a sentence-sized child).

#### How run 5 works (`strategies/parent/`)

- **Children** = the structure-aware chunks of run 3, already stored with their vectors in
  `chunks_structure`. **No new embeddings**: run 5 only changes what is sent.
- **Parent** = the child's whole section (article, recital, annex) if it has at most 800 words.
  97% of the 1,213 sections fit (median 149 words). The 34 longer ones, such as AI Act Art. 3
  (definitions, 2,622 words) or Art. 5 (1,761 words), are split into blocks of up to 800 words of
  neighbouring chunks, and a child's parent is the block that holds it. 1,673 children give
  1,258 parents.
- **Search**: the 20 best children (4 times the 5 places), then their parents, best first. If
  two children share a parent, the parent is sent **once** and the next one fills the place,
  so the answer model always gets 5 different pieces of text.
- **Evidence scoring** is unchanged: a quote counts as found if it is inside one of the 5 texts
  sent. Words sent therefore matters even more than before: a bigger text contains more quotes
  simply by being bigger.

The same code works for any document whose sections are bigger than its chunks.

#### What to expect

- **Found and recall should rise**: a parent holds its child's neighbours, so evidence in the
  next paragraph now arrives too.
- **Words sent will rise a lot**: estimated at 1,170 at the very least (the parents of run 3's
  top 5), and more once freed places are filled, against 1,037 for run 3. Probably about
  1.5 to 2 times as many words.
- **MRR may rise**: several children of one article now merge into one place, which leaves room
  for other parents.
- Search scores alone cannot show the real goal, complete answers with conditions and
  exceptions. The 3A correction showed that most incomplete answers came with the whole article
  already present, so a graded run is needed before calling run 5 better.

#### Tests added

| Test | Protects |
|---|---|
| Parents are whole sections or blocks of neighbouring chunks | A short section is one parent; a long one becomes blocks within the limit |
| Each parent is sent once, best first | Duplicates merge with the best score; the 5-place limit holds |

Checks (offline): `uv run pytest` 39 passed; `evaluate --check --strategy parent` finds every
quote.

#### Your run: run 5 (no embedding quota needed)

```bash
uv run python -m regassist.evaluate --retrieval-only --strategy parent --label "3C run 5: parent-child on structure"
uv run python -m regassist.experiments
uv run python -m regassist.experiments --compare eval/results/20261205-170733-retrieval-all.json "$(ls -t eval/results/*-retrieval-all.json | head -1)"
```
There is no ingest step: the children are run 3's stored chunks. The comparison is with run 3,
so the difference is only what is sent.

#### Results: run 5, search only (2026-12-05)

Run file: `eval/results/20261205-173257-retrieval-all.json`, compared with run 3
(`20261205-170733-retrieval-all.json`). No ingest, no embeddings.

| Questions | Measure | Structure (3) | Parent-child (5) |
|---|---|---|---|
| Old (92) | found | .89 | **.91** |
| Old (92) | recall@5 | .93 | **.95** |
| Lookalike (28) | MRR@5 | .80 | **.82** |
| Lookalike (28) | wrong law | **.16** | .18 |
| All (120) | MRR@5 | .79 | **.82** |
| All (120) | words sent | **1,037** | 1,602 (+54%) |

Fixed 2, broken 0: `multi-fria-dpia` and `case-loan-ai`, both failures since phase 2. `multi`
found .57 to .71. Every search score is the best so far, except wrong law.

**But at equal words, parent-child loses.** The result file has the rank of every evidence quote,
so sending only the top 3 parents (about the words of run 3) can be scored offline:

| | Words sent | Old: found | Old: recall | Lookalike: MRR |
|---|---|---|---|---|
| Structure, top 5 chunks | ~1,037 | **.89** | **.93** | **.80** |
| Parent-child, top 3 parents | ~981 | .81 | .86 | .79 |
| Parent-child, top 5 parents | ~1,600 | .91 | .95 | .82 |

So the gain in search scores comes from **sending more text, not from finding better**. Per word,
plain structure-aware chunks are better.

How the two fixes happened: in both, several children of one article (AI Act Art. 27) and of
the same recitals used to take several places. Parent-child merges them into one place, so a
deeper result moves up: GDPR Art. 35 into place 5 for `multi-fria-dpia`, Annex III into place 5
for `case-loan-ai`. **Merging duplicates is a simple form of diversity**: five different texts
cover more than five pieces of the same article. Phase 5 (reranking) has related methods.

**What decides run 5 is answers, not search.** Its promise is complete answers: the rule and
its conditions and exceptions arrive together. Search scores cannot measure that, and 54% more
words also means 54% more input tokens per answer. Two graded runs, run 3 and run 5, use no
embedding quota and answer the question directly:
- If parent-child's answers are clearly more complete (PASS up, fewer "missing exception"
  failures), the extra tokens buy something.
- If not, structure-aware chunks give the same answers for less.

#### Results: graded runs 3 and 5 (2026-12-11)

Files: `20261211-112943-full-all` (structure), `20261211-114321-full-all` (parent-child).

| | window (3A) | structure | parent-child |
|---|---|---|---|
| Passed, of 120 | 87 (.72) | 94 (.78) | 97 (.81) |
| basic / hard / lookalike | .88 / .70 / .50 | .86 / .74 / .71 | .92 / .74 / .71 |
| Words sent per question | 1,289 | 1,037 | 1,602 |
| Input tokens per answer | 2,069 | 1,729 | 2,486 (+44% on structure) |

**On paper parent-child wins by 3 questions. It does not.** Between the two runs, 8 questions
went from fail to pass and 5 from pass to fail. Each of the 13 was checked against what was
actually sent and answered:

| Cause of the flip | Questions | Evidence |
|---|---|---|
| Parent-child really helped | `case-loan-ai` | Merged duplicates freed a place, Annex III came in with the fraud exception |
| Possibly helped | `ai-fine-sme` | Article 99 is 4 chunks and was sent whole; the structure answer was garbled |
| Answer model worded it differently | `gdpr-breach-deadline`, `dpdp-child-consent`, `messy-breach-hrs`, `case-hospital-dpo`, `sit-eu-records-lookup`, `every-teen-ads`, `sit-police-algorithm` | The text needed was already in both prompts |
| Judge graded the same claim differently | `ref-gdpr-17`, `every-delete`, `messy-dpia` | The same sentence passed in one run and failed in the other |
| Grading bug | `none-nist-score` | The judge counted "I don't know based on these documents" as an unsupported claim |

So 11 of 13 flips are chance. Example: Article 33 is a single chunk, so both runs got the same
article, yet only one answer mentioned "reasons for the delay".

**The lesson, noise.** The answer model and the judge are both language models, and neither
gives the same output every time. With 120 questions, a gap of a few passes between two runs
means nothing on its own. Read the flipped questions before believing a PASS change.

**What is solid: both new splits against the 3A baseline.** 13 questions were fixed in *both*
runs and only 3 broke in both (`nist-risk-tolerance`, `gap-nudify`, `gap-my-company`). Two
independent runs agreeing is much better evidence than one total. The gain is largest on
lookalike questions (.50 to .71).

**What chunking cannot fix.** 18 questions failed in both runs. Only 4 of them are missing
evidence from the top 5 (`messy-ai-fine`, `which-consent-age`, `which-after-breach`,
`cmp-dpo-gdpr-led`: phases 4 and 5). The rest had the evidence or have no answer in the
documents: the problem is the answer prompt or the grading.

**Decision.** Run 6 builds on structure chunks. Parent-child stays an option for run 7: it
needs no new embeddings, only the `--strategy` switch. Its extra 44% of input tokens has not
been shown to buy better answers.

#### Grading fix: "I don't know" is not a claim

The judge sometimes listed the sentence "I don't know based on these documents" as one of the
answer's claims, found no source for it, and failed an honest answer. That sentence is now left
out of the claims before grading (`evaluate.py`, `grade`). Rescoring the saved verdicts offline:

| Run | Passed before | Passed after | Changed |
|---|---|---|---|
| window (3A) | 87 | 88 | `none-capital-gains` |
| structure | 94 | 95 | `gap-my-company` |
| parent-child | 97 | 99 | `none-nist-score`, `gap-my-company` |

The saved result files and `experiments.md` keep the old numbers. The conclusion for run 5 does
not change: `none-nist-score` was already counted as a grading flip.

### Run 6: contextual chunking (H)

**The problem it targets.** A chunk is embedded with only its law's short name and section title.
A paragraph saying "the controller shall notify the breach within 72 hours" looks almost the same
in the GDPR, the EUDPR (EU institutions) and the Law Enforcement Directive (police). The words
that tell them apart, who the law covers, are in Article 1 or 2, not in the chunk.

**The method.** A model reads each chunk and writes a short note: who and what the rule covers,
and its topic in everyday words. The note is embedded together with the chunk.

```
before:  title: LED, Article 30 | text: <chunk>
after:   title: LED, Article 30 | text: <note> <chunk>
```

**Choices made here.**
- **Only search changes.** The answer model reads the original legal text, never the note. A
  wrong note can hurt ranking, but it can never be quoted as law, and words sent stay the same
  as run 3, so any difference comes from search.
- **20 chunks per model call**, so 88 calls instead of 1,673.
- **The model sees the document's first 800 words** (title, subject, scope), not the whole law.
  Published contextual retrieval sends the whole document with every chunk; for our long laws on
  a free tier that is far too much text.
- **Notes are cached** in `context_notes`. A rewritten note would differ and need a new embedding.
- **No numbers in notes**, so a note cannot pull a search towards a wrong deadline or amount.
- Chunks stay the structure chunks, in their own collection `chunks_contextual`.

**Cost.** 88 calls to the answer model, then 1,673 embeddings: no vector can be copied, because
every embedded text is new. At 1,000 texts a day that is 2 days.

#### Your run: run 6

1. Free a search index (the free tier allows 3). This deletes only the sentence run's index; its
   chunks stay, and rerunning its ingest recreates the index.

```bash
uv run python -c "from regassist import store; from regassist.config import require_settings; store.get_collection(require_settings()).database['chunks_sentence'].drop_search_index('vector_index')"
```

2. Write the notes and read the samples before spending embedding quota:

```bash
uv run python -m regassist.strategies.contextual.ingest --notes-only
```

3. Embed and store (run again the next day when the daily limit stops it):

```bash
uv run python -m regassist.strategies.contextual.ingest
```

4. Score the search and compare with run 3:

```bash
uv run python -m regassist.evaluate --retrieval-only --strategy contextual --label "3C run 6: contextual on structure"
uv run python -m regassist.experiments
uv run python -m regassist.experiments --compare eval/results/20261205-170733-retrieval-all.json "$(ls -t eval/results/*-retrieval-all.json | head -1)"
```

**What would count as success:** lookalike MRR above .80 and wrong-law below .16 (run 3), without
losing found on the old 92 questions.

#### Notes check before embedding (2026-12-11)

All saved notes were read from `context_notes` and searched for words that name whom each law
applies to. This is a rough keyword count, but the gap is large:

| Document | Notes | Name its own field or actors |
|---|---|---|
| Law Enforcement Directive (police, courts) | 196 | **18%** |
| GDPR | 349 | 48% |
| EUDPR (EU institutions) | 244 | 55% |

Many notes read the same as a GDPR note, for example "conditions under which communication of a
personal data breach to the data subject may be delayed". The method only helps if the note
carries what the chunk lacks. Most notes also opened with "This rule covers", which adds nothing.

**Change:** the instructions now demand that every note begins with whom the document applies to,
in everyday words, even when the passage only says "controller". Changed before any embedding,
so the cost is 88 model calls. The change is based on reading the notes, not on question scores.

**The lesson:** read what a model generated for your index before you pay to embed it. "Add
context" can easily produce a summary of the passage, which the embedding already has.

Run again, then continue with step 3 once the new notes have been checked:

```bash
uv run python -m regassist.strategies.contextual.ingest --notes-only
```


##### Second check, new instructions

nis2 was not finished (the run stopped on a timeout); the other six documents were read.

| Document | Notes that say whom it is about |
|---|---|
| Law Enforcement Directive | 100% (was 18%), but through "crimes" and "competent authorities"; "police" in only 3% |
| EUDPR | 100% (was 55%) |
| GDPR | only 4% name companies or organisations; 77% copy the formal title |

**Decision: embed these notes.** The two lookalike laws this run targets are now marked. Known
weaknesses, kept on purpose so we measure the method instead of polishing it against our own
questions: GDPR notes repeat the law's long title (which the EUDPR shares in part), and the
model prefers legal terms over everyday words. If the run disappoints, the next idea is to write
the "who" once per document and let each note give only the topic.

**Network errors now retry.** Two long runs had stopped on a dropped connection and a timeout.
`gemini.with_retry` retried only errors Gemini sent back; it now also retries when no reply
arrives.
