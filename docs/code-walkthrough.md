# Code walkthrough (phases 1 and 2)

Every file in `src/regassist/`, line by line. `L12` means line 12. Line numbers match
the code at the end of phase 2. Concepts are in [phase-1.md](phase-1.md) (embeddings,
cosine similarity, HNSW) and [phase-2.md](phase-2.md) (evaluation metrics).

Read in this order: [the flow](#the-flow), then the files in the order they are used.

## Python used in this code

| Syntax | Meaning |
|---|---|
| `def f(x: str) -> int:` | A function. `: str` and `-> int` are type hints: notes for readers and editors, not enforced |
| `"""text"""` | A multi-line string. Placed first in a file or function, it is its documentation |
| `f"page {n}"` | f-string: the value of `n` is inserted into the text |
| `[x * 2 for x in items if x > 0]` | List comprehension: build a list in one line |
| `{...}` with `key: value` | A dictionary |
| `items[1:]`, `items[-1]`, `items[a:b]` | All but the first; the last; from `a` up to, not including, `b` |
| `a or b` | `a` if it is non-empty, otherwise `b` |
| `x if condition else y` | One-line if/else |
| `raise`, `try`, `except` | Signal an error; attempt something; handle the error |
| `@dataclass` | Writes the boilerplate for a class that mainly holds values |
| `yield` | Hands back one value and pauses; the function resumes for the next one |
| `lambda: f()` | A small unnamed function, used to run `f()` later |

## The flow

### A. Ingestion (run once; safe to repeat)

```
ingest.main()
 ├─ require_settings()                    config.py   read .env
 ├─ for each of 4 documents: chunks_for()
 │    ├─ read_pages()                     parse.py    PDF -> text per page
 │    ├─ clean_lines()                    parse.py    remove headers and footers
 │    ├─ split_sections()                 parse.py    group lines by article
 │    ├─ check the section count          stop if parsing went wrong
 │    └─ build_chunks()                   chunk.py    300-word pieces with ids
 ├─ for each document: store_document()
 │    ├─ ask MongoDB which ids exist
 │    ├─ embed() 20 new chunks at a time  gemini.py   text -> 768 numbers
 │    ├─ insert them                      store.py    binary vectors
 │    └─ delete outdated chunks
 └─ ensure_vector_index()                 store.py    make vectors searchable
```

### B. Chat (every question)

```
chat.main()
 ├─ settings, Gemini client, MongoDB collection
 ├─ check: index ready, same embedding model
 └─ loop: answer()
      ├─ embed_query()      question -> 768 numbers
      ├─ vector_search()    5 closest chunks
      ├─ build_prompt()     numbered sources + question
      ├─ generate()         Gemini writes the answer
      └─ print answer, sources, tokens, time
```

### Your first question, traced

"What AI practices does the AI Act prohibit ?"

1. The question got the prefix `task: question answering | query:` and became 768 numbers.
2. MongoDB returned three chunks of Article 5 (0.914, 0.904, 0.897) and two preamble
   chunks (0.896, 0.889).
3. The prompt held those five texts. With the instructions it was 2230 tokens.
4. Gemini wrote 833 tokens in 3.3 s. Retrieval took 0.7 s.

## config.py: settings

- **L1** `import os`: access to environment variables.
- **L2** `dataclass`: used on L11.
- **L3** `Path`: file paths as objects.
- **L5** `load_dotenv`: reads a `.env` file.
- **L7** `ROOT`: `__file__` is this file's path; `resolve()` makes it absolute;
  `parents[2]` goes up past `regassist` and `src` to the `RAG` folder.
- **L8** `DATA_DIR`: `/` joins paths, giving `RAG/data`.
- **L11** `@dataclass(frozen=True)`: generate the constructor and forbid later changes.
- **L12-18** `Settings`: the six values the program needs. `judge_model` was added in
  phase 2.
- **L21** `get_settings`: builds a `Settings` object.
- **L22** copies the lines of `.env` into environment variables, without overwriting
  ones that already exist.
- **L23-31** `os.getenv(name, "")` reads a variable, or `""` if absent.
  `os.getenv(name) or "default"` also uses the default when the value is blank. L30
  picks the model that grades answers.
- **L34-35** `require_settings`: the strict version, with its description.
- **L36** reads the settings.
- **L38** the three values that have no safe default.
- **L39** for each name, `getattr` reads that field; empty ones are collected in
  capitals, as they appear in `.env`.
- **L40-41** if anything is missing, stop the program with a message naming it.
- **L42** otherwise return the settings.

## parse.py: PDF to sections

- **L1** description of the file.
- **L3** `re`: regular expressions, which are text patterns.
- **L4, L6** `dataclass`, and `PdfReader` from `pypdf`.
- **L9-17** `Document`: facts about one source file. `first_page: int = 1` has a default.
- **L20-32** `DOCUMENTS`: one `Document` per PDF. Values are in the field order: id,
  path, short name, citation title, style, expected heading count, first page.
- **L35-40** `NOISE`: a pattern per style for header and footer lines. In a pattern,
  `( )?` means optional, `\.` a real dot, `|` or, `\d+` digits, `\S+` non-space
  characters, `.*` anything.
- **L43-46** `Section`: a name and a list of `(line text, page number)` pairs.
- **L49-50** `read_pages`: open the PDF and return one string per page; `or ""` covers
  a page with no text.
- **L53** `clean_lines`: takes the page strings and returns clean lines.
- **L54** start with an empty list.
- **L55** loop over pages; `enumerate(..., start=1)` also gives the page number.
- **L56-57** `continue` skips pages before `first_page`.
- **L59** `re.sub` deletes each soft hyphen (`\xad`) and the whitespace after it, which
  rejoins split words. `replace` turns non-breaking spaces into normal ones.
- **L60** split the page at newlines, `strip()` surrounding spaces, drop empty lines.
- **L61-62** in DPDP, a first line made only of digits is the page number; remove it.
- **L63** keep each line, paired with its page, unless the **whole** line matches the
  noise pattern.
- **L64** return the list.
- **L67-68** `heading_title`: collects the title that follows a heading.
- **L69** start with an empty title.
- **L70** look at up to four lines; `_` ignores the page number.
- **L71** the line is a continuation if it starts in lower case (`text[:1]` is the
  first character), or the title so far ends in a word like "of". `\b` marks a word
  edge and `$` the end of the text.
- **L72-73** once we have a title and the line is not a continuation, stop (`break`).
- **L74** otherwise add the line to the title.
- **L75** return it.
- **L78-79** `split_sections`: returns the sections and the numbered heading count.
- **L80** text before the first heading belongs to `Preamble`.
- **L81** `count`: numbered headings seen.
- **L82** `in_appendix`: becomes true at the first NIST appendix.
- **L83** loop over lines; `i` is the position.
- **L84** the next line's text, or `""` on the last line.
- **L85** `name = None` means "not a heading" until proven otherwise.
- **L86-87** EU style: is the whole line `Article` and a number? `(\d+)` captures the number.
- **L89** accept it only if it is the next number (`article[1]` is the captured text).
- **L90-91** count it and name the section with its title.
- **L92-93** a line like `ANNEX III`; `split()[1]` takes `III`.
- **L94-95** India style: does the line start with a number, a dot and a capital letter?
- **L96-97** again require the next number.
- **L98** join this and the next line, cut at the `.—` after the title, keep the first part.
- **L99** name the section.
- **L100-103** two unnumbered parts of the DPDP file.
- **L104-106** NIST style: match `1.`, `3.1` or `1.2.1` followed by a title. `(?: )`
  groups without capturing. Inside appendices the match is switched off.
- **L107** is the line `Appendix A:`?
- **L108-110** count a numbered heading; `rstrip('.')` removes a trailing dot.
- **L111-113** enter appendix mode and name the section.
- **L114-115** the summary heading.
- **L116-117** if this line was a heading, start a new section.
- **L118** add the line to the latest section (`sections[-1]`).
- **L119** return the sections that have lines, plus the count.

## chunk.py: sections to chunks

- **L1** description.
- **L3** `hashlib`: fingerprints (hashes).
- **L4, L6** regular expressions, and the two classes from `parse.py`.
- **L8-9** window size and overlap, in words.
- **L12** `windows`: cuts a list into overlapping pieces.
- **L13** first piece starts at 0.
- **L14** loop while there are items; an empty list produces nothing.
- **L15** hand back the next piece.
- **L16-17** if that piece reached the end, finish.
- **L18** move forward 250 (300 minus 50).
- **L21-23** `embedding_text`: the exact string sent to the embedding model.
- **L26** `build_chunks`: returns a list of chunk dictionaries.
- **L27** keyed by id, so identical chunks are stored once.
- **L28** for each section:
- **L30** for each line, then each word in it: `\S+\s*` is a word with the space after
  it. Adding `"\n"` keeps line breaks. Each word is paired with its page.
- **L31** for each window of words:
- **L32** `join` glues the words back into text.
- **L33** add the title prefix.
- **L35** SHA-256 turns model, size and text into a 64-character id. `encode()`
  converts text to bytes.
- **L36-46** the chunk. `window[0][1]` is the page of the first word, `window[-1][1]`
  of the last.
- **L47** return the chunks.

## gemini.py: calls to Gemini

- **L1** description.
- **L3-5** tools for JSON, patterns and waiting.
- **L7-8** Google's library, its error classes and its data types.
- **L10** vector size.
- **L11** error codes worth retrying: too many requests (429) and server errors.
- **L14-15** our own error type; `pass` means it adds nothing to a normal error.
- **L18-19** `make_client`: connect with the API key; give up on a request after 90 s
  (the unit is milliseconds).
- **L22** `with_retry`: takes a function `call` and runs it up to 8 times.
- **L23** `attempt` counts 0 to 7.
- **L24-25** run it; on success, return at once.
- **L26** catch errors from the API.
- **L27-28** errors like 400 will not fix themselves; `raise` passes them on.
- **L29** turn the error details into text so they can be searched.
- **L30-31** a daily limit cannot be waited out; raise our error. `from error` keeps
  the original attached.
- **L32-33** no attempts left: pass the error on.
- **L35** look for the wait time Google suggests.
- **L36** use it plus 1 s; otherwise wait 5, 10, 20, 40, then at most 60 s
  (`2**attempt` is 2 to the power of `attempt`).
- **L37** say what is happening; `flush=True` prints immediately.
- **L38** wait, then the loop tries again.
- **L41** `embed`: texts in, one vector per text out.
- **L44** wrap every text in its own `Content` object (otherwise they merge into one vector).
- **L45** ask for 768 numbers.
- **L46** call the API through `with_retry`. The `lambda` delays the call so it can be repeated.
- **L47** take the numbers from each result.
- **L48-49** fail loudly if the count is wrong.
- **L50** return the vectors.
- **L53-55** `query_text`: the question with the prefix the embedding model expects.
  Evaluation uses it too, as part of the cache key.
- **L58-59** `embed_query`: embed that text and return the only vector (`[0]`).
- **L62-63** `generate`: asks a model. `schema=None` means the argument is optional.
- **L64** the system instruction holds the standing rules.
- **L65-67** with a schema, the model must reply with JSON of that exact shape.
- **L69-72** `call`: note the time, ask the model, return the response and the seconds taken.
- **L74** run `call` with retries. Time spent waiting on rate limits is not counted.

## store.py: MongoDB

- **L1** description.
- **L3** `time`: waiting.
- **L5-8** certificate bundle, MongoDB binary type, client, and index model.
- **L10-11** the settings class and vector size from our files.
- **L13-14** collection and index names.
- **L17** `get_collection`.
- **L19** create the client; `tlsCAFile` fixes certificate checking; wait up to 10 s to
  find the server. It connects when first used.
- **L20** pick the database, then the `chunks` collection.
- **L23-25** `to_binary`: pack the vector as 32-bit floats.
- **L28-29** `index_ready`: look up our index; `any` is true if it reports `queryable`.
- **L32** `ensure_vector_index`: create if needed, then wait.
- **L33** an empty list means the index does not exist.
- **L34-35** index the `embedding` field: 768 dimensions, cosine similarity.
- **L36** ask Atlas to build it.
- **L37** report it.
- **L38** the latest time we will wait until. `monotonic` is a clock that never jumps back.
- **L39** repeat until ready.
- **L40-41** too long: stop with advice.
- **L42** check again in 5 s.
- **L45** `vector_search`: returns the closest chunks.
- **L46** the search description: index, field, question vector, number of results.
- **L47-48** exact mode compares every vector.
- **L49-50** normal mode examines 20 candidates per wanted result.
- **L51** `aggregate` runs a pipeline of stages; `list` collects the results.
- **L52** stage 1: search.
- **L53** stage 2: add the similarity score to each result.
- **L54** stage 3: drop the vector, which we do not need back.

## ingest.py: runs ingestion

- **L1** description, also shown by `--help`.
- **L3** `argparse`: command-line options.
- **L4, L6-7** timing, API errors, and MongoDB's update operation.
- **L9-12** our other files.
- **L14** chunks per embedding request.
- **L17** `chunks_for`: one document from PDF to chunks.
- **L18** full path of the file.
- **L19-20** stop if it is missing.
- **L21** read and clean.
- **L22** split into sections.
- **L24-26** wrong heading count means a bad parse: stop.
- **L27** return the chunks.
- **L30-31** `store_document`: saves one document's chunks.
- **L32** all current ids.
- **L33** which of them are already stored (`$in`: any of this list). A `set` makes
  lookups fast.
- **L34** the chunks still missing.
- **L35** step through them 20 at a time.
- **L36** the current batch.
- **L37** their embedding strings.
- **L38** get vectors.
- **L40** `zip` pairs each chunk with its vector; `{**c, ...}` copies the chunk and adds
  the vector; `insert_many` saves the batch.
- **L41** progress.
- **L42-45** for chunks that already existed, overwrite every field except `_id`
  (`$set`), all in one request.
- **L47** delete this document's chunks whose id is not current (`$nin`: not in the list).
- **L48-49** report deletions.
- **L50** how many were new.
- **L53** `main`: the whole run.
- **L54-56** define and read the `--dry-run` option.
- **L57** a dry run needs no secrets.
- **L60** chunk every document first.
- **L61-65** print statistics. `{x:12}` pads to 12 characters; `:.0f` shows no
  decimals. The `{... for c in chunks}` set keeps unique section names.
- **L66** total chunks.
- **L67-68** a dry run ends here.
- **L70-71** connect to Gemini and MongoDB.
- **L72-73** start the timer and counter.
- **L74-77** store each document and add up new chunks.
- **L78-80** daily quota: explain and stop.
- **L81-82** any other Gemini error: explain and stop.
- **L83** build or check the index.
- **L84-85** summary.
- **L88-89** run `main` when started with `python -m`, not when merely imported.

## chat.py: questions and answers

- **L1** description.
- **L3-4** command-line arguments and timing.
- **L6-8** error classes for network, Gemini and MongoDB problems.
- **L10-11** our files.
- **L13** chunks retrieved per question.
- **L15-22** `SYSTEM`: the rules the answer model must follow.
- **L25** `build_prompt`.
- **L26-27** number each hit from 1 and format it as `[n] document | section` plus its
  text; `join` separates them with blank lines.
- **L28** sources first, question last.
- **L31** `answer`: handles one question.
- **L32** start timing.
- **L33** embed the question.
- **L34** search.
- **L35-37** nothing returned: advise and leave.
- **L38** note when retrieval ended.
- **L39** generate the answer. `generate` also returns a duration, which `_` ignores.
- **L40** print it, or a notice if empty.
- **L41** for each source:
- **L42-43** show `p. 5` for one page or `pp. 5-6` for two; `\` continues the line.
- **L44** print number, score to 3 decimals, document, section, pages.
- **L45** token counts reported by Gemini.
- **L46-48** print tokens and the two durations.
- **L51** `main`.
- **L52-54** settings and connections.
- **L55-56** no searchable index: stop.
- **L57** which embedding models made the stored vectors.
- **L58-59** they must be exactly the one in `.env`.
- **L61** words typed after the command (`sys.argv[1:]`) become a single question.
- **L62-64** otherwise print the welcome text.
- **L65** loop until told to stop.
- **L67** use the command-line question, or ask for one.
- **L68-69** empty, `exit` or `quit` ends the program.
- **L70** answer it.
- **L71-72** Ctrl+C or Ctrl+D ends quietly.
- **L73-74** service errors print (first 600 characters) and the loop continues.
- **L75-76** in single-question mode, exit with a failure code.
- **L77-78** single-question mode ends after one answer.
- **L81-82** run `main` when started as a program.

## evaluate.py: scoring (phase 2)

- **L1** description, also shown by `--help`.
- **L3-10** options, hashing, JSON, patterns, statistics, timing, dates, and `Literal`
  (a value limited to listed choices).
- **L12-15** error classes, and `BaseModel` for describing data shapes.
- **L17-21** our own files. Evaluation reuses chat's prompt and search, so it tests the
  real system.
- **L23-24** the two question files and where results are written.
- **L25** depth of the second search.
- **L26** the refusal sentence that chat's instructions ask for.
- **L27** points per grade.
- **L29-40** `JUDGE_SYSTEM`: the grading rules given to the judge model.
- **L43-46** `KeyPoint`: one point of the reference answer, what the answer says about
  it, and whether it is the same, missing or changed.
- **L49-53** `Claim`: one statement in the answer, the closest source text, how they
  differ, then yes or no. Asking for the difference first makes the judge compare
  before deciding.
- **L56-59** `Verdict`: the full reply the judge must return.
- **L62-64** `supported`: yes only if the judge said yes **and** named no difference.
  `strip` removes spaces, dots and quotes around the word.
- **L67-68** `judged_correctness`: turns the verdict into a grade.
- **L69** the status of every key point.
- **L70-71** anything changed, or nothing right: incorrect.
- **L72-73** something missing, or any unsupported claim: partial.
- **L74** otherwise correct.
- **L77-80** `citations_ok`: the pattern finds `[1]` or `[1, 2]`; at least one number is
  needed and all must be between 1 and 5.
- **L83-84** `normalise`: collapse whitespace and ignore capitals.
- **L87-88** `contains`: same document **and** the quote appears in the chunk text.
- **L91-93** `evidence_ranks`: for each piece of evidence, the position of the first
  result that contains it.
- **L96** `retrieval_scores`: turns ranks into numbers.
- **L97** the ranks that were found.
- **L99-101** `hit`: found anything. `recall`: share found. `complete`: found all.
- **L102** reciprocal rank: 1 divided by the best position.
- **L103** recall in the deeper search.
- **L107-109** `load_questions`: read one file or both, tagging each question with its set.
- **L112-116** `check_questions`: collect problems, starting with repeated ids.
- **L118-119** unanswerable questions must have no evidence; all others must have some.
- **L120-121** every key-fact pattern must match the reference answer, which catches a
  wrongly written pattern before it costs a run.
- **L122-124** every quote must be inside at least one chunk.
- **L125** an empty list means all is well.
- **L128-129** `cached`: avoid paying twice for the same work.
- **L130** one hash of all the inputs; `\x1f` separates them.
- **L131-133** return a saved value if there is one.
- **L134-136** otherwise run `make`, save, return. If `make` fails, nothing is saved.
- **L139-141** `judge`: ask the judge model and check the reply fits `Verdict`.
- **L144-145** `judge_prompt`: sources and question, then reference, then the answer.
- **L148** `grade`: grades one answer.
- **L149** can this question be answered from the documents?
- **L150** the refusal sentence and the answer, both lower-cased, with quotes, stars and
  dots trimmed.
- **L151-152** a refusal is the bare sentence, or, for an answerable question, any reply
  that opens with it.
- **L153-156** a refusal is graded by rule: right only if unanswerable.
- **L158-160** otherwise ask the judge, cached by model, rules, reply shape and prompt.
- **L161-165** the code derives the grade and faithfulness, and keeps the verdict so you
  can read it.
- **L167-168** key facts: every pattern must appear in the answer. `None` if the
  question has no patterns.
- **L169** citations are required for answered, answerable questions.
- **L170-171** record refusal and points.
- **L172-173** `passed`: correct, fully supported, facts present and citations valid.
- **L174** return the grade.
- **L177-181** `evaluate_question`: get the question vector, from the cache or Gemini.
- **L182-184** search exactly as chat does.
- **L185-187** start the result row.
- **L188-189** compare with exact search.
- **L190-193** if there is evidence, search 20 deep and score both.
- **L194-195** retrieval-only mode ends here.
- **L197** the same prompt chat would build.
- **L199-203** ask the answer model; keep text, duration and token counts.
- **L205** cached by model, instructions and prompt.
- **L206-209** add the answer and grade to the row.
- **L212-214** `mean`: average of one field, skipping missing values.
- **L217-220** `summarise`: group rows: all, then each set, then each type.
  `dict.fromkeys` keeps unique names in order.
- **L221-226** average every score in every group.
- **L227-228** rows that have a grade.
- **L229-231** `tally`: how many passed a check, out of how many it applied to.
- **L233-239** overall checks, tokens and answer time.
- **L242-244** `scorecard`: build the text; `show` prints `-` for a missing number.
- **L246-250** table columns; answer columns appear only if answers were graded.
- **L251-254** header and one row per group. `:>9` right-aligns in 9 characters.
- **L255-262** the overall lines.
- **L263-266** questions where some evidence was missed.
- **L267-275** every answer that did not pass, with all its reasons.
- **L276** join the lines.
- **L279-292** `JUDGE_CASES`: six made-up cases, one correct and five with a known fault.
- **L295-296** `check_judge`: test the examiner.
- **L297-301** grade each case without the cache.
- **L302-304** count it right if the judge accepts exactly the correct answer.
- **L305** the judge's score out of 6.
- **L308-316** options. Only one mode at a time; `--set` picks the questions.
- **L317** only `--check` needs no secrets.
- **L318-320** judge test, then stop.
- **L322-329** load and validate; `--check` ends here.
- **L331-332** warn if the model would grade itself.
- **L333-334** connect.
- **L335-339** refuse to score if the database does not match the current code.
- **L341-346** evaluate one by one, showing progress.
- **L347-350** on quota or service errors, stop; finished calls stay cached.
- **L352-353** summarise and print.
- **L354-358** record the settings behind these scores.
- **L359-364** save everything to a dated file.
- **L367-368** run `main` when started as a program.

## Tests

Run with `uv run pytest`. They use no network. `assert x` fails the test if `x` is
false; `monkeypatch` temporarily replaces something for one test.

| Test | What it does |
|---|---|
| `test_environment_overrides_defaults` | Sets one variable, blanks another; expects the set value and the default |
| `test_evidence_needs_the_right_document_and_ignores_line_breaks` | A quote in the wrong document does not count |
| `test_retrieval_scores` | Checks hit, recall and reciprocal rank on known ranks |
| `test_question_sets_shape` | Two sets, unique ids, short quotes, key-fact patterns match references |
| `test_every_quote_is_in_the_documents` | Every quote exists in a chunk; skipped without the PDFs |
| `test_cache_runs_work_once_per_input` | Same inputs run once |
| `test_exact_refusal_is_graded_without_the_judge` | Refusals are graded by rule |
| `test_code_decides_the_grade_from_the_judges_points` | Six verdicts, each with the grade the code must give |
| `test_citations` | Accepts real source numbers only |
| `test_a_correct_verdict_still_fails_without_the_key_fact_or_a_citation` | A lenient judge cannot pass a wrong number or an uncited answer |
| `test_summary_and_scorecard` | Averages and printed output |
| `test_missing_secret_stops_with_its_name` | Removes the database name; expects an exit naming it |
| `test_eu_headings_follow_sequence_and_noise_is_dropped` | Feeds fake pages with a quoted `Article 58`; expects only Articles 1 and 2 |
| `test_india_sections_ignore_contents_pages_and_footnotes` | Expects contents pages, footnotes and schedule rows to create no sections |
| `test_windows_overlap_cover_everything_and_leave_no_redundant_tail` | Checks overlap and that no item is lost |
| `test_chunk_ids_are_stable_and_change_with_the_model` | Same input, same id; new model, new id |
| `test_retry_waits_as_told_then_succeeds` | Fake 429 asking for 7 s; expects an 8 s wait, then success |
| `test_daily_quota_and_bad_requests_are_not_retried` | Expects no waiting |
| `test_old_chunks_survive_a_failed_run_and_go_after_a_full_one` | A fake database fails mid-run; old chunks must remain until a run completes |
