# Phase 1: cited chatbot

Status: **done.** The chat answers with cited sources. Quality is not yet measured
(phase 2). Line-by-line code explanation: [code-walkthrough.md](code-walkthrough.md).

## Goal

Ask a question in the terminal and get an answer from four documents, with the
document, section and page it came from. This is the baseline that later phases must
beat.

## The pipeline

```
Ingestion (run once, safe to repeat)
  PDF -> parse.py -> sections -> chunk.py -> chunks -> gemini.embed -> MongoDB -> vector index

Question (each time)
  question -> gemini.embed_query -> $vectorSearch -> top 5 chunks -> prompt -> Gemini -> answer + sources
```

| File in `src/regassist/` | Job |
|---|---|
| `config.py` | Read `.env`; stop if a secret is missing |
| `parse.py` | PDF text to clean, named sections |
| `chunk.py` | Sections to overlapping chunks with stable ids |
| `gemini.py` | Embedding and answer calls, retries |
| `store.py` | MongoDB connection, vector index, search |
| `ingest.py` | Runs the ingestion pipeline |
| `chat.py` | Runs the question loop |

## Setup done in this phase

| Step | Command or change |
|---|---|
| Rename the package | `src/incidentiq` moved to `src/regassist`; name changed in `pyproject.toml` |
| Add libraries | `uv add pypdf google-genai` |
| Get the NIST PDF | `curl` into `data/raw/nist/`; the other three PDFs were downloaded by hand |
| Record exact versions | `uv.lock` |

## Step 1: parsing (`parse.py`)

A PDF stores characters at positions on a page, not paragraphs or headings. `pypdf`
rebuilds lines of text, and we reconstruct the structure from those lines.

### 1a. Cleaning

| Problem seen in these files | Fix |
|---|---|
| Running headers and footers on every page (`EN OJ L, 12.7.2024`, `IndiaCode`, `Page 5`) | `NOISE`: one regex per style, matched against the **whole** line, so body text that merely mentions a journal survives |
| Soft hyphen splitting words (`internat` / `ional`) in GDPR | Remove the soft hyphen and the line break after it |
| Non-breaking spaces | Replaced by normal spaces |
| DPDP printed page numbers | Dropped when the first line of a page is only digits |
| Covers and tables of contents (DPDP pages 1-4, NIST pages 1-5) | `first_page` skips them. A contents page names every topic, so it would match many questions while answering none |

### 1b. Splitting into sections

Each line is checked for a heading. Rules differ per document style:

| Style | Heading | Guard against false matches |
|---|---|---|
| `eu` (AI Act, GDPR) | A line that is only `Article N`; `ANNEX III` | `N` must be the previous number + 1. Amending articles quote other laws' headings, which are out of sequence |
| `india` (DPDP) | `5. Notice.—` | Same sequence rule, so footnotes (`*1.`) and schedule rows (`1. Breach`) are ignored |
| `nist` | `3.1 Valid and Reliable`, `Appendix A:` | Number matching stops at the first appendix, where numbered lists look like headings |

`heading_title` collects a title that wraps onto more lines: it continues while the
next line starts in lower case or the title so far ends in a word such as "of" or
"the". A body that began in lower case would be swallowed into the title. A unit test
caught this on made-up input.

Text before the first heading becomes the section `Preamble` (in EU laws, the recitals).

### 1c. The safety check

Every document declares how many numbered sections it must have. If parsing finds a
different number, ingestion stops **before** spending quota or touching the database.
This fired during development: I had guessed 19 for NIST and the real number is 23.

| Document | Numbered | All sections | Chunks | Average words |
|---|---|---|---|---|
| EU AI Act | 113 articles | 127 | 406 | 257 |
| GDPR | 99 articles | 100 | 257 | 244 |
| DPDP Act | 44 sections | 47 | 65 | 179 |
| NIST AI RMF | 23 headings | 28 | 67 | 250 |
| **Total** | | | **795** | |

(Measured with `--dry-run`.)

## Step 2: chunking (`chunk.py`)

An embedding squeezes a whole text into one vector. A very long text blurs many ideas
together; a very short one loses context. We start in the middle.

- **Section first, then window.** A chunk never crosses a section boundary, so its
  citation is exact. This is already partly structure-aware; phase 3 compares it with
  other strategies.
- **300 words** per window, roughly 400 tokens (an approximation: no tokenizer is used).
- **50 words overlap**, so a sentence cut at one edge is whole in the neighbour.
- Sections shorter than 300 words become one chunk.
- Words keep their line breaks, so lists such as (a), (b), (c) stay readable.

Example with size 10 and overlap 3 over items 0-24: `0-9`, `7-16`, `14-23`, `21-24`.

### What is embedded

```
title: EU AI Act, Article 5: Prohibited AI practices | text: <chunk text>
```

This is the [document format for gemini-embedding-2](https://ai.google.dev/gemini-api/docs/embeddings).
The title matters: the third window of Article 5 may never say "AI Act" or
"prohibited", and the title carries that into its vector.

### Stable ids

`_id = sha256(model | dimensions | embedded text)`. The same input always gives the
same id, so a stored chunk is never embedded again. Changing the text, title, model or
dimensions produces a new id.

## Step 3: embeddings (`gemini.py`)

An embedding is a list of numbers, here 768, positioned so that texts with similar
meaning point in similar directions.

### Cosine similarity, worked example

`cos(a, b) = (a . b) / (|a| x |b|)`

With `a = (1, 2, 2)` and `b = (2, 1, 2)`:

- dot product `a . b = 1x2 + 2x1 + 2x2 = 8`
- lengths `|a| = sqrt(1+4+4) = 3`, `|b| = 3`
- `cos = 8 / 9 = 0.889`

MongoDB [reports](https://www.mongodb.com/docs/vector-search/query/aggregation-stages/vector-search-stage/)
cosine results as `score = (1 + cos) / 2`, giving `0.944`. Scores run from 0 to 1.

### A trap in the model

`gemini-embedding-2` turns a plain list of strings into **one combined vector**. Each
text must be wrapped in its own `Content` object. `embed` also checks that the number
of vectors equals the number of texts.

### Queries are formatted differently

```
task: question answering | query: <your question>
```

Documents and queries get different prefixes because a question and its answer are
worded differently.

### Live check on made-up text

| | Result |
|---|---|
| Two texts in one call | Two vectors of 768 numbers, each of length 1.0 |
| Question vs "Personal data breaches must be notified." | cos 0.81 |
| Question vs "Bananas are yellow." | cos 0.51 |

Even unrelated text scores about 0.5, so compare scores with each other, not with zero.

### Rate limits

| Situation | Behaviour |
|---|---|
| 429 (too many requests) or a 5xx server error | Wait the time Google states, otherwise 5, 10, 20, 40, 60 s; up to 8 attempts |
| Daily quota (`PerDay` in the error) | Stop with a clear message; progress is kept |
| Other errors, such as 400 | Fail immediately; retrying cannot help |

## Step 4: storing (`store.py`, `ingest.py`)

One document per chunk in the `chunks` collection of your database:

| Field | Meaning |
|---|---|
| `_id` | Hash described above |
| `doc_id`, `document`, `short_name` | Which law, its version label, its short name |
| `section`, `page_start`, `page_end` | Used in citations |
| `text` | What the answer model reads |
| `embedding_model` | Prevents mixing vectors from two models |
| `embedding` | BSON binary vector, 32-bit floats: about 3 KB for 768 numbers |

Order of work in `store_document`, chosen so a failure cannot lose data:

1. Ask which ids already exist.
2. Embed only the missing chunks, 20 at a time, saving after **each** batch.
3. Update titles and pages of existing chunks.
4. Only then delete this document's chunks that no longer exist.

If a run stops at step 2, old chunks remain. After an interrupted re-chunking, old and
new chunks coexist until a run completes.

## Step 5: the vector index

Comparing a question with every vector is exact but grows with the data. Atlas builds
an **HNSW** index: a layered graph linking each vector to near neighbours. A search
enters at a sparse top layer and walks toward closer vectors, examining only a few. It
is **approximate**: it can occasionally miss a true neighbour.

| Setting | Value | Why |
|---|---|---|
| `numDimensions` | 768 | Must equal the embedding size |
| `similarity` | `cosine` | Compares direction |
| `numCandidates` | `limit x 20` = 100 | More candidates: better recall, slower |
| `exact` | off | `exact=True` compares everything; useful to measure what HNSW misses |

The index is created after all documents are stored, and ingestion waits until it is
queryable. The index updates shortly after writes, not instantly.

## Step 6: retrieval and answer (`chat.py`)

1. Embed the question.
2. `$vectorSearch` returns the 5 closest chunks (`TOP_K`).
3. The prompt numbers them `[1]` to `[5]` with document and section.
4. The system instruction requires citations, requires "I don't know based on these
   documents." when the answer is absent, forbids filling gaps from memory, and tells
   the model to treat source text as data. That last rule reduces, but does not remove,
   the risk of instructions hidden in documents (prompt injection).
5. The answer, the five sources with scores and pages, token counts and timings print.

Startup checks: the index is queryable, and stored vectors come from the model in
`.env`.

The citation numbers are written by the model and are **not verified** by code (phase 8).
The listed sources are everything retrieved, not only what the answer used.

## Tests

`uv run pytest` runs 9 offline tests; none call Gemini or MongoDB.

| Test | Protects |
|---|---|
| Config override and missing secret | Settings behaviour |
| EU heading sequence, noise, soft hyphen | Parsing |
| India contents pages and footnotes | Parsing |
| Window overlap and coverage | No lost or redundant text |
| Stable ids | No repeat embedding |
| Retry waits; no retry on daily quota or 400 | Quota handling |
| Failed run keeps old chunks | No data loss |

## Known weaknesses of this baseline

Keep these in mind when reading answers; later phases measure and fix them.

| Weakness | Possible effect |
|---|---|
| Footnotes stay in the text | Noise inside sections |
| Chapter and section headings fall at the end of the previous article | A chunk can match the next chapter's topic |
| All recitals are one `Preamble` section | Citations give pages, not recital numbers |
| Tables (DPDP schedule, NIST core) are flattened | Rows and columns may mix |
| DPDP commencement footnote sits inside section 2 | Date questions cite section 2 |
| Only 5 chunks retrieved | Long provisions, such as AI Act Article 5, may arrive incomplete |
| Vector search only | Exact references such as "Article 6(2)" may be missed |
| AI Act text is the 2024 original | Obligation dates may be outdated |
| No memory | Follow-up questions lack context |
| A document removed from `DOCUMENTS` | Its chunks stay in the database |
| A network error during ingestion | Ends with a traceback; run again to resume |

## Run it

```bash
cd /Users/harshshah/Projects/RAG
uv run python -m regassist.ingest --dry-run   # offline: the table above
uv run python -m regassist.ingest             # embeds what is missing, builds the index
uv run python -m regassist.chat
```

To look at one real chunk without calling any service:

```bash
uv run python -c "
from regassist.ingest import chunks_for
from regassist.parse import DOCUMENTS
c = [c for c in chunks_for(DOCUMENTS[0], 'gemini-embedding-2') if c['section'].startswith('Article 5:')]
print(len(c), 'chunks'); print(c[0]['section'], c[0]['page_start'], c[0]['page_end']); print(c[0]['text'])
"
```

Questions to try:

| Question | Where the answer should come from |
|---|---|
| What AI practices does the AI Act prohibit? | AI Act Article 5 |
| How soon must a personal data breach be reported to the supervisory authority under GDPR? | GDPR Article 33 |
| What is the maximum penalty in India for failing to take reasonable security safeguards? | DPDP Schedule |
| What are the four functions of the NIST AI RMF Core? | NIST Section 5 |
| What is the capital gains tax rate in India? | Nowhere: it should say it doesn't know |

## Results

### First ingestion run (stopped on request)

| Observation | Value |
|---|---|
| Chunks stored before stopping | 160 of 795 (all AI Act) |
| Rate-limit replies | 429 after about 80 chunks, again after 160; the code waited and continued |
| Vector index | Not created yet (it comes after the last chunk) |

The 429s are consistent with a limit of about 30,000 tokens per minute (80 chunks), but
the error's quota name was not recorded, so this is an inference.

### Full run and chat (run by you)

The chat starts only when the vector index is ready, and ingestion creates the index
only after every document is stored. So ingestion, index creation and `$vectorSearch`
work on this cluster.

| Question | Top score | Tokens in / out | Retrieval + answer |
|---|---|---|---|
| What AI practices does the AI Act prohibit? | 0.914 | 2230 / 833 | 0.7 s + 3.3 s |
| What is the Capital Gains Tax in India? | 0.794 | 1512 / 10 | 0.7 s + 0.9 s |

A score of 0.914 is a cosine of 0.83; 0.794 is 0.59.

#### Question 1, checked against the PDF

| Finding | Detail |
|---|---|
| Correct | All eight points (a) to (h) of Article 5(1) are listed |
| **Wrong paraphrase** | Source: offences punishable "for a **maximum period** of at least four years". Answer: "a custodial sentence or detention order of at least four years". This changes the meaning. The correct text is in Article 5, which was retrieved |
| Weakened wording | "reasonably likely to cause" became "likely to cause" in one point |
| Incomplete | Article 5 has 7 chunks; 3 were retrieved. The conditions and authorisation rules in its later paragraphs are absent |
| Authority not stated | The advertising note comes from a preamble recital, which explains the law; the answer did not say so |
| **Outdated** | The [Commission page](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai) reports an added ninth prohibition applying from 2 December 2026, from the AI Omnibus. Our PDF predates it |

#### Question 2

Correct refusal. Five DPDP chunks were still retrieved (probably matching "India"),
because search always returns the nearest 5, relevant or not. It cost 1512 input
tokens to say "I don't know". A score cut-off could avoid that, but two questions are
too few to choose one.

### What this means for later phases

| Observation | Phase |
|---|---|
| Errors are only found by reading the source: we need a test set and faithfulness scores | 2 |
| Return the whole article once one of its chunks matches (parent-child) | 3 |
| Add the amendment, with version metadata | 3 |
| Recitals took 2 of 5 places: label and filter by authority | 3, 4 |
| Skip or shrink the answer call for weak matches | 6 |
| Check each claim against its cited source | 8 |
