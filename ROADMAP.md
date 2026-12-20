# Roadmap: Tech and AI regulation assistant

A chatbot that answers questions on tech and AI regulation with citations, built as
advanced RAG and then made agentic. It is a learning tool, not legal advice.

- Target design: [regulation-rag-architecture.html](architecture-diagram/regulation-rag-architecture.html)
- Documents: [docs/data-plan.md](docs/data-plan.md)

Rules: finish a phase, measure it on the same test questions, then start the next. A
component stays only if it improves accuracy enough to justify its cost.

This is a learning project: every phase gets a `docs/phase-N.md` explaining the
concept, each implementation step, why it was chosen, the code, the commands and the
measured results. A phase is not done without it. Phase 0: [docs/phase-0.md](docs/phase-0.md).

| Phase | Build | New tools | Done when |
|---|---|---|---|
| 0. Base | Project skeleton, config, tests | python-dotenv, pytest | `pytest` passes (done) |
| 1. Cited chatbot | Small corpus: parse, one simple chunking strategy, embed, store, vector search, answer with citations, command-line chat | google-genai, pymongo, pypdf | A question returns an answer citing document and section (done) |
| 2. Evaluation | 30-50 questions with expected answer and exact supporting text, including multi-hop and unanswerable ones. hit@5, MRR, answer quality, tokens, latency | Own judge and retrieval scores in plain Python (Ragas deferred) | One command prints a scorecard (done; baseline in [docs/phase-2.md](docs/phase-2.md)) |
| 3. Ingestion and chunking | 3A: add lookalike laws and questions, wrong-law score, experiment log, new baseline. 3B: sentence-aware splitting with parsing clean-up, structure-aware and semantic chunking. 3C: parent-child and contextual chunking on the best split, then a full graded run | Decided per step | A strategy is chosen by scores ([experiment log](docs/experiments.md)) |
| 4. Hybrid search | Atlas Search BM25 plus vectors, our own RRF, metadata filters | Atlas Search | Better on article numbers and exact terms |
| 5. Reranking | Retrieve 20, rerank to 5 | Reranker, chosen in this phase | Scores up, answer prompt smaller |
| 5b. Keeping up to date | Incremental indexing: add the AI Act amendment and the medium corpus, version and date metadata, answer from the text in force | - | Changed documents re-indexed without a full rebuild; version questions pass |
| 6. Cost control | Query router, semantic cache, context compression, large corpus | - | Fewer tokens per question at equal accuracy |
| 7. Conversation | Chat memory, rewriting follow-up questions | - | Follow-up test questions pass |
| 8. Agent | Tools (search again, follow cross-reference, compare laws, date calculation), evidence grading, capped retries, abstain, citation check | LangGraph (decided in this phase) | Better multi-hop scores, fewer unsupported answers |
| 9. Graph | Links between articles, definitions and obligations | MongoDB `$graphLookup` first, Neo4j if needed | Kept only if multi-hop scores improve |
| 10. Observability and UI | Tracing, cost per stage, API, web chat | Langfuse, FastAPI | Each question is traceable |

## Choices

| Job | Choice | Cost |
|---|---|---|
| Embeddings | `gemini-embedding-2` at 768 dimensions | Free tier for the small corpus; Google Cloud credit with billing for larger runs |
| Database | MongoDB Atlas free cluster: documents, vectors, BM25 | Free, 0.5 GB |
| Answers | `gemini-3.5-flash-lite`; compare with `gemini-3.8-flash` | Free tier (3.8 Flash paid from 2027-01-01) |
| Reranker | Decided in phase 5 | Open |

- No fallback model and no local model.
- Changing the embedding model means re-embedding the whole corpus.
- A chunk is only embedded if its text hash and model are not already stored.
- On "too many requests", wait and retry. If the daily quota is used up, stop with a
  clear message and resume later.
- Gemini free tier content is used to improve Google's products. Send only public or
  made-up documents there, and no personal details in chat.
