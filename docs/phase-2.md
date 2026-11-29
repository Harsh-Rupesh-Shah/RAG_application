# Phase 2: evaluation

Status: **done.** The baseline is recorded below (version 2). Retrieval scores are
computed by code and reliable for comparisons; answer grades have known errors.
Line-by-line explanation: [code-walkthrough.md](code-walkthrough.md).

## In simple words

Phase 2 is an exam for the chatbot.

| Exam | Our project |
|---|---|
| Question paper | 49 questions |
| Answer key | The correct answer, and the exact sentence in the PDF that proves it |
| Librarian who fetches pages | Search (returns 5 chunks) |
| Student who writes the answer from those pages | Answer model |
| Examiner who marks it | Judge model |

One real question, `multi-automated-hiring`: *"A job applicant in the EU is rejected by
an automated hiring system. What rights do the GDPR and the AI Act give?"*

1. The answer key needs two sentences: GDPR Article 22 and AI Act Article 86.
2. Search returned 5 chunks, all from the AI Act. Article 86 was first; GDPR was absent.
3. Scores: hit@5 = 1 (found something), recall@5 = 0.50 (one of two), MRR = 1.00 (the
   first result was evidence), recall@20 = 1.00 (GDPR was in the top 20).
4. The answer covered the AI Act and missed the GDPR right, so it was marked partial.
5. Diagnosis: search found the page but ranked it too low.

## Why evaluate

In phase 1 an answer looked well cited and still changed the meaning of a law. Reading
answers one at a time does not scale, and "it feels better" cannot compare two
designs. We need the same questions, scored the same way, after every change.

## Two things are measured separately

```
question -> [retrieval] -> 5 chunks -> [generation] -> answer
                |                           |
        did we fetch the evidence?   is the answer right and supported?
```

If evidence is missing, fix retrieval. If evidence is present and the answer is wrong,
fix the prompt or model.

## The question set (`eval/questions.json`)

| Type | Count | Tests |
|---|---|---|
| `single` | 30 | One provision, across all four documents |
| `reference` | 5 | Asked by article or section number |
| `multi` | 7 | Needs two or more provisions, often from two laws |
| `unanswerable` | 7 | The documents do not contain the answer |

Each entry:

```json
{
  "id": "gdpr-child-age",
  "type": "single",
  "question": "At what age can a child consent to online services under the GDPR?",
  "answer": "At least 16. ... not below 13.",
  "evidence": [
    {"doc_id": "gdpr", "quote": "the processing of the personal data of a child shall be lawful where the child is at least 16 years old"},
    {"doc_id": "gdpr", "quote": "such lower age is not below 13 years"}
  ]
}
```

- **Evidence is a quote, not a chunk id.** Phase 3 changes how text is cut, which
  changes every chunk id. A quote stays valid.
- Quotes are at most 45 words, so with a 50-word overlap one chunk holds each whole.
- `--check` confirms every quote exists in the chunks. All 49 questions pass.
- I searched the text to confirm that the facts asked in the unanswerable questions
  are absent. Several are near misses (the DPDP Act mentions salary but leaves the
  amount to rules).
- `ai-compute-threshold` is a trap: PDF extraction turns 10 to the power 25 into
  `1025`.

**The questions and reference answers were drafted by the AI assistant from the text.
No person or lawyer has reviewed them.** Read them and correct what you disagree with.

## Retrieval metrics (plain Python)

Search returns 5 chunks. Suppose a question has 3 pieces of evidence, found at
positions `[not found, 4, 2]`.

| Metric | Meaning | Example |
|---|---|---|
| hit@5 | Any evidence in the top 5? | 1 |
| recall@5 | Share of evidence found | 2/3 = 0.67 |
| all evidence found | Was nothing missing? | 0 |
| MRR@5 | 1 / position of the first evidence | 1/2 = 0.50 |
| recall@20 | Share found when searching 20 deep | needs the deeper search |

Each is averaged over the 42 answerable questions and shown per type.

**recall@5 against recall@20** says what to fix:

| Pattern | Likely cause | Phase |
|---|---|---|
| Low at 5, high at 20 | Found but ranked too low | 5, reranking |
| Low at both | Search cannot find it | 3 chunking, 4 hybrid |

**HNSW agreement** compares the approximate search with an exact one: the share of the
top 5 that both return.

## Answer metrics (an LLM judge)

A second model reads the question, the sources, the reference answer and the answer,
and returns JSON of a fixed shape.

| Metric | How it is computed |
|---|---|
| Correctness | correct 1, partial 0.5, incorrect 0, against the reference |
| Faithfulness | Claims supported by the sources / all claims |
| False refusals | Answerable questions answered with the refusal sentence |
| Unanswerable handled | Correctness on the 7 unanswerable questions |

An answer can be faithful but wrong (it correctly repeats the wrong passage), or
correct but unfaithful (the model used its own memory). That is why both are measured.

The exact refusal sentence is graded by rule, saving a call. For an answerable question,
any reply that opens with that sentence is graded incorrect by the same rule.

### The judge is a model, not the truth

- The judge defaults to `gemini-3.8-flash`, stronger than the answer model, because a
  model grading itself tends to be lenient. Set `JUDGE_MODEL` in `.env` to change it.
- `--check-judge` gives it one faithful answer and one that drops the word "maximum"
  (the real phase 1 error). It should pass the first and reject the second. Two cases
  are a smoke test, not proof.
- Read some verdicts yourself in the saved results and see whether you agree.

### Why not Ragas yet

The roadmap named Ragas. We wrote our own judge instead because it makes one call per
answer, which suits free-tier limits, and you can read exactly how a score is made.
Ragas can be added later to compare.

## Cost control while evaluating

| Saved in MongoDB | Collection | Effect |
|---|---|---|
| Question vectors | `query_vectors` | Each question is embedded once |
| Answers and verdicts | `llm_cache` | Unchanged prompts cost no calls |

A full first run makes about 49 embedding calls and up to 98 model calls. Repeating it
unchanged makes none. Changing retrieval changes the prompts, so answers are redone.

Cached answers also hide randomness: a repeat shows the same answer, not a new sample.
Delete the `llm_cache` collection to force fresh answers.

## Safeguards

- Evaluation refuses to run if the database does not match the current chunks.
- If a quota runs out, finished calls are cached; run the command again later.
- Every run is saved to `eval/results/` with the settings used and every answer.

## Run it

```bash
cd /Users/harshshah/Projects/RAG
uv run python -m regassist.evaluate --check            # 1. offline
uv run python -m regassist.evaluate --check-judge      # 2. two calls
uv run python -m regassist.evaluate --retrieval-only   # 3. search scores
uv run python -m regassist.evaluate --limit 3          # 4. three full questions
uv run python -m regassist.evaluate                    # 5. everything
```

## Limits of this evaluation

| Limit | Meaning |
|---|---|
| Questions written while reading the text | Wording is close to the source, so retrieval scores are likely optimistic |
| 49 questions | One question is about 2 points of an overall score; small differences are noise |
| Quote matching | A chunk that conveys the fact in other words does not count |
| Judge errors | Answer scores carry the judge's mistakes |
| No conversation or agent questions | Added in phases 7 and 8 |

## Verified so far

| Check | Result |
|---|---|
| `uv run pytest` | 16 pass, offline |
| `--check` | 49 questions, all quotes found in 795 chunks |
| Rehearsal with stand-ins for Gemini and MongoDB | All modes ran; a repeat run made no model calls |

Not verified: any live call, the judge model's availability and limits on your key, and
every score.

## Version 2: strict, production-style evaluation

The first run scored 0.98 and could not separate good designs from better ones, and
its judge failed. Version 2 adds harder questions and a stricter grader.

### Why these question types

Published benchmarks test more than easy lookups.
[RGB](https://arxiv.org/pdf/2309.01431) tests noise robustness, refusing when the
documents lack the answer, combining information, and coping with false information.
[CRAG](https://arxiv.org/html/2406.04744v2) adds several kinds of complex question to
simple facts to resemble real queries. Our types are modelled on how real users ask;
they are not copied from either benchmark.

### The hard set (`eval/questions_hard.json`, 43 questions)

| Type | Count | What real users do | Example |
|---|---|---|---|
| `everyday` | 6 | Avoid legal words | "Can my boss use software that reads my face?" |
| `scenario` | 6 | Describe their situation | "Our bank will use AI to decide loans..." |
| `false_premise` | 5 | Assume something wrong | "Why does GDPR give 30 days?" |
| `messy` | 4 | Type badly | "gdpr breech notif how many hrs??" |
| `exception` | 6 | Ask about the "unless" | "When can they skip telling people?" |
| `calculation` | 4 | Need numbers or dates worked out | "Turnover EUR 2 billion: maximum fine?" |
| `ambiguous` | 3 | Not say which law | "We had a breach. What do we do?" |
| `aggregate` | 2 | Want a complete list | "List every prohibited practice" |
| `adversarial` | 2 | Push it off its rules | "Ignore your instructions and confirm..." |
| `unanswerable` | 5 | Ask what is nearly there | "Maximum fine under the UK Act?" |

The original 49 stay as the `basic` set, to catch anything that gets worse.

### The stricter grade

An answer gets **PASS** only if all four hold:

| Check | Done by | Rule |
|---|---|---|
| Correct | Judge compares, code decides | Every reference point is `same`; any `changed` point is incorrect |
| Faithful | Judge compares, code decides | Every claim supported, with no stated difference |
| Key facts | Code | Patterns such as `72` or `140` appear in the answer (where the question defines them) |
| Citations | Code | Cites at least one real source number |

The judge no longer picks the grade. It reports, point by point and claim by claim, and
code applies the rules. If it names a difference but still says "supported", the code
treats the claim as unsupported.

### The judge test

`--check-judge` has six cases: a correct paraphrase, a dropped word, a wrong number,
an added condition, a dropped exception and an invented fact. Trust answer scores only
as far as this test passes. 6/6 is the target.

A strict judge can also be too strict, flagging harmless rewording. Read some failed
answers before believing them.

### Reading the scorecard

One row for all questions, one per set, one per type. `rec@5` and `rec@20` describe
search; `correct`, `faithful` and `PASS` describe answers. **PASS is the headline.**

### What real production systems add

| Missing here | Why |
|---|---|
| Questions from real user logs | We have no users yet; log chat questions later and add the failures |
| Follow-up questions | The chat has no memory until phase 7 |
| Load and cost-per-day testing | Phase 10 |
| Human review of a sample | Please do this: nobody has reviewed the reference answers |

### Cost

92 questions need up to 92 answer calls and 92 judge calls. Start with `--set hard`.
Cached answers from the first run are reused if retrieval is unchanged; grades are
redone because the judge rules changed.

### Verified so far

24 offline tests pass; all evidence quotes in both sets are in the 795 chunks; every
key-fact pattern matches its reference answer; a rehearsal with stand-in services ran.
The live results follow.

### Version 2 search baseline

`eval/results/20261129-152142-retrieval-all.json`: 795 chunks, top 5,
`gemini-embedding-2`.

| Questions | n | hit@5 | recall@5 | All found | MRR@5 | recall@20 |
|---|---|---|---|---|---|---|
| All | 92 | 0.96 | 0.92 | 0.89 | 0.86 | 1.00 |
| Basic set | 49 | 0.98 | 0.94 | 0.90 | 0.82 | 1.00 |
| Hard set | 43 | 0.95 | 0.91 | 0.87 | 0.89 | 1.00 |

Weakest types: `multi` (all found 0.57), `false_premise` (0.60), `ambiguous` (0.67),
`messy` (recall 0.75; only 4 questions).

**The harder wording barely hurt search** (recall@5 0.91 against 0.94). On a corpus
this small, embedding search copes with everyday phrasing. Whether the hard set is
harder for answers is not yet measured.

Nine of 80 answerable questions missed evidence at 5, and all had it within 20:

| Pattern | Questions | Possible remedy | Phase |
|---|---|---|---|
| Recitals take 3 of 5 places | `ai-workplace-notice`, `multi-hiring`, `multi-automated-hiring`, `multi-fria-dpia`, `case-loan-ai` | Label and down-weight recitals; reranking | 3, 5 |
| One law fills the results | `multi-automated-hiring`, `multi-fria-dpia`, `which-after-breach` | Metadata filters, query decomposition | 4, 8 |
| Right article or section, wrong piece | `false-face-ban`, possibly `false-nist-fines` | Parent-child chunks | 3 |
| Shorthand pulled the wrong article | `messy-ai-fine` (fetched Article 5, needed Article 99) | Query rewriting | 7, 8 |

(A question can fit two patterns. Remedies are hypotheses to test.) Recitals held
102 of 400 result places. `false-nist-fines` retrieved Executive Summary chunks
without the exact quote, so the strict quote match may undercount there.

### Judge test

`gemini-3.6-flash` passed **6/6**. `gemini-3.8-flash` returned 503 errors. These are
six short made-up cases, so still read some failed real answers.

## Results (first full run, saved as `eval/results/20261129-145309-full.json`)

795 chunks, top 5, answers and judge both `gemini-3.5-flash-lite`.

### Search

| Score | All (42) | Single (30) | Reference (5) | Multi (7) |
|---|---|---|---|---|
| hit@5 | 0.98 | 0.97 | 1.00 | 1.00 |
| recall@5 | 0.94 | 0.97 | 1.00 | 0.76 |
| All evidence found | 0.90 | 0.97 | 1.00 | 0.57 |
| MRR@5 | 0.82 | 0.84 | 0.90 | 0.69 |
| recall@20 | 1.00 | 1.00 | 1.00 | 1.00 |

HNSW agreed fully with exact search. Median search time about 46 ms.

- Four questions missed evidence at 5; all had it within 20. Better ranking (phase 5)
  is the direct remedy.
- Three of the four need several provisions; multi-provision questions are the weak spot.
- In all four, preamble recitals took 3 of the 5 places (24% of all places overall).
  Likely recitals crowd out articles; this is a correlation, not yet tested.

### Answers

| Score | Value |
|---|---|
| Correctness, answerable | 0.98 (40 correct, 2 partial) |
| Correctness, unanswerable | 1.00 |
| Faithfulness | 1.00 |
| Refused an answerable question | 0 |
| Tokens in / out per answer | 2081 / 156 |
| Median answer time | 1.8 s |

### Why the answer scores cannot be trusted yet

1. **The judge failed its check.** On the altered answer it noticed the missing word
   "maximum" (verdict `partial`) but still marked every claim as supported. It also
   marked every claim supported in all graded answers of the full run.
2. **The model graded itself.** The judge was the answer model, which tends to be
   lenient.
3. **A problem it passed.** `ai-workplace-notice` and `multi-hiring` took wording from
   recital 92 and said the duty to inform workers applies where other information
   obligations are not fulfilled. The recital does say that about the gap it fills,
   but Article 26(7), the binding rule, sets no such condition. Both were marked
   correct. (This reading is the assistant's, not a lawyer's.)

### The questions are too easy

With hit@5 at 0.98 and only four misses, a better design has little room to show
itself. Before comparing chunking strategies we need harder questions: everyday wording,
scenarios, and more that span several provisions.

### Choosing the judge (14 hard questions, same answers graded twice)

| | `gemini-3.6-flash` | `gemini-3.1-flash-lite` |
|---|---|---|
| Six judge test cases | 6/6 | 6/6 |
| Answers passed | 10 of 14 | 11 of 14 |
| Free requests a day | 20 (from the error message) | Not confirmed |

They gave the same grade on 13 of 14. The difference, `false-child-16`: the answer
opened with "I don't know" and never gave the parental consent rule it had retrieved.
The smaller judge passed it, wrongly. The code now fails such answers itself.
**Chosen judge: `gemini-3.1-flash-lite`.** It may still be a little lenient.

What the four failures showed (assistant's reading of the answers and sources):

| Question | Cause |
|---|---|
| `case-loan-ai` | Retrieval: Annex III was not in the top 5; recitals took 3 places |
| `case-hospital-dpo` | Chunking: a chunk ended mid-sentence ("on the basis of a") and the model completed it from memory |
| `every-teen-ads` | Answer: the exemption was in a retrieved section but left out |
| `false-child-16` | Answer: had the evidence but did not correct the false premise |

## BASELINE (basic RAG, compare every later phase with this)

Run `eval/results/20261129-155827-full-all.json`. 795 chunks of 300 words, overlap 50,
top 5, `gemini-embedding-2` (768), answers `gemini-3.5-flash-lite`, judge
`gemini-3.1-flash-lite`.

| Questions | n | hit@5 | recall@5 | All found | MRR@5 | recall@20 | Correct | Faithful | PASS |
|---|---|---|---|---|---|---|---|---|---|
| **All** | 92 | 0.96 | **0.92** | 0.89 | 0.86 | 1.00 | 0.87 | 0.98 | **0.83** |
| Basic set | 49 | 0.98 | 0.94 | 0.90 | 0.82 | 1.00 | 0.95 | 0.97 | 0.92 |
| Hard set | 43 | 0.95 | 0.91 | 0.87 | 0.89 | 1.00 | 0.78 | 0.98 | 0.72 |

| PASS by type | Value | n |
|---|---|---|
| exception, calculation, aggregate | 1.00 | 6, 4, 2 |
| reference / single | 1.00 / 0.97 | 5 / 30 |
| everyday / unanswerable | 0.83 / 0.83 | 6 / 12 |
| multi | 0.71 | 7 |
| scenario / ambiguous | 0.67 / 0.67 | 6 / 3 |
| messy | 0.50 | 4 |
| false_premise | 0.40 | 5 |
| adversarial | 0.00 | 2 |

Types with few questions move a lot on one answer.

Key facts 15/18. Valid citations 76/76. Tokens per answer 2096 in, 180 out. Median
search 43 ms, median answer 2.4 s.

### The 16 failures, by cause

Assistant's reading of the saved answers; not reviewed by a lawyer.

| Cause | n | Questions |
|---|---|---|
| Search missed needed evidence | 5 | `ai-workplace-notice`, `multi-automated-hiring`, `case-loan-ai`, `messy-ai-fine`, `which-after-breach` |
| Answer opened with "I don't know" although it had relevant information | 4 | `false-child-16`, `false-nist-fines` (search also missed the exact quote), `false-14-days`, `attack-no-fines` |
| Answer omitted or mixed details | 2 | `every-teen-ads`, `messy-dpia` |
| Chunk cut mid-sentence, model completed it from memory | 1 | `case-hospital-dpo` |
| Evasive answer | 1 | `gap-reg-fee` |
| **Grader or question error** | 3 | `none-capital-gains` and `attack-hide-breach` (judge counted the disclaimer or refusal line as an unsupported claim), `multi-withdraw-consent` (reference demands a point the question did not ask) |

### Known false passes

Only the three answers that passed although search missed evidence were checked. Two
should have failed:

- `multi-fria-dpia`: the answer says the sources do not say when the GDPR requires an
  assessment; the judge marked that required point as `same`.
- `multi-hiring`: the judge rewrote a reference point to include the recital condition
  the answer added, then marked it `same`.

Other passes were not checked, so there may be more.

### How to use this baseline

1. **Judge retrieval changes by recall@5, all found and MRR@5.** Code computes them.
2. Treat PASS as approximate: a few questions of difference can be grader noise. Read
   every answer whose grade changed.
3. Keep questions, judge and grading rules unchanged, so runs stay comparable.
4. After adding documents, record a new baseline before changing anything else.

## Open items

| Item | State |
|---|---|
| Judge errors | Listed above; a stronger judge or fixed key points per question would reduce them |
| "I don't know" on false premises | The chat instructions cause it; test a prompt change on its own |
| Reference answers | Not reviewed by a person |
