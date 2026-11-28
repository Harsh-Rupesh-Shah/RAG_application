# IncidentIQ: advanced RAG review and cost optimisation

I read the diagram's text, since the HTML is mostly embedded Archify viewer code. It has three blocks:

- **A. Ingestion:** parse and clean, parent-child chunking, metadata and contextualization, then three indexes (pgvector, BM25, Neo4j graph).
- **B. Query:** query understanding and decomposition, an adaptive router, dense, BM25 and graph retrieval, RRF fusion, a cross-encoder reranker, context compression with evidence grading, an OpenAI answer, and citation verification. It has an agentic retry loop capped at a fixed number of iterations. Example sizes are 40 chunks, RRF down to 20, reranker down to 5.
- **C. Eval:** Ragas and Langfuse.

## 1. Would building this teach advanced RAG?

**Mostly yes.** It covers the core advanced-RAG techniques. The patterns match the catalogs on GitHub: [NirDiamant/rag_techniques](https://github.com/NirDiamant/rag_techniques) (reranking, GraphRAG, Self-RAG, CRAG, agentic RAG) and [ofermend/RAG_Techniques](https://github.com/ofermend/RAG_Techniques). The [awesome-llm-apps](https://mintlify.com/Shubhamsaboo/awesome-llm-apps/rag/advanced-techniques) CRAG example uses the same grade, rewrite, retrieve loop. I didn't find one repo that combines hybrid search, reranking, graph and self-correction, so this project would be a real integration exercise. I haven't checked star counts, licenses or maintenance for any of these repos.

**What the diagram doesn't show.** These gaps are in the diagram, not necessarily in your plan:

1. **No ground-truth eval dataset.** Ragas needs a golden Q&A set or synthetic test set. Without it you can't show which component helps.
2. **No ablation plan.** You need to compare dense only, then add BM25, reranker, graph and agentic loop one at a time. That comparison is where the understanding comes from, and the diagram has no step for it.
3. **No query-time cost or latency tracking per stage.** Langfuse is there, but there's no per-component budget or comparison.
4. **No semantic cache, which matters for point 2 below.**
5. **No model routing.** One OpenAI box is shown for everything.
6. **No ingestion update path.** Re-indexing, deleting stale chunks, versioning and incremental graph updates are all missing.
7. **No access control or filtering** at retrieval time, and no guardrails against prompt injection in retrieved documents.
8. **Graph retrieval has no stated purpose.** [One paper](https://arxiv.org/pdf/2607.24663) found a graph doesn't improve first-stage ranking and only helps multi-hop and troubleshooting queries. Its date looks odd, so verify it before relying on it. You need multi-hop test questions, or the graph is cost with no visible benefit.
9. **Node label problem.** The diagram's own note says Postgres full-text search isn't automatically BM25, so decide on a real BM25 implementation.

## 2. Can it be low cost and high accuracy?

You're right that the full pipeline as drawn is high cost. Part of what you said is a misconception, though. Advanced RAG isn't "accuracy at any cost". Good design puts the expensive steps behind cheap gates. Accuracy per dollar is the real skill.

**Where the cost comes from:**
- **Graph indexing is the biggest cost.** Microsoft says [LazyGraphRAG](https://www.microsoft.com/en-us/research/blog/lazygraphrag/) matches vector RAG indexing cost, which is about 0.1% of full GraphRAG. One [secondary source](https://dev.to/saurabh_naik_b213f3bbeafe/graphrag-vs-vector-rag-when-the-knowledge-graph-pays-for-itself-3386) puts the gap near 1000x, but it's unverified. [Microsoft's cost explainer](https://techcommunity.microsoft.com/blog/azure-ai-services-blog/graphrag-costs-explained-what-you-need-to-know/4207978) says embeddings are cheap and graph building is the expensive part.
- **Query-time cost** comes from the decomposition and grading LLM calls, the agentic retries, and large contexts sent to the answer model.

**Cost levers that keep accuracy:**

| Lever | What it does | Where it fits |
|---|---|---|
| Semantic cache | Skips the whole pipeline on repeat questions | Before query understanding. It carries a risk of reusing wrong answers ([paper](https://arxiv.org/pdf/2605.27494)), so use a high similarity threshold. |
| Adaptive router | Simple questions take dense+BM25 only. The graph and decomposition run only for multi-hop questions. | You already have this box. Make it a rules or small-model classifier, not a frontier LLM. |
| Small models for helper steps | Use a mini model for query rewrite, grading and compression. Keep the strong model only for the final answer. | Follows the FrugalGPT idea from the [cost-optimization search results](https://atypicalesper.github.io/dev-atlas/ai/08-ai-in-production/04-cost-optimization). |
| Reranker | Already cuts 40 chunks to 5, so the answer prompt is small | Keep it. It's the best accuracy-per-token step. |
| Query-aware compression | Drops irrelevant sentences before the answer call | [AWS](https://aws.amazon.com/blogs/machine-learning/reduce-rag-costs-on-amazon-bedrock-with-query-aware-compression/) notes the compressor model has its own cost. [LLMLingua](https://redis.io/blog/llm-token-optimization-speed-up-apps/) is another option. Measure it, because a [paper](https://arxiv.org/pdf/2608.19535) reports cases where compression overhead cancels the gain. |
| Prompt caching | Static system prompt and instructions are billed at a discount | Provider feature. Cheap to turn on. |
| Hard caps | Limit retries to 1–2 and set a token budget per query | Already in your diagram as capped iterations. |
| Lazy or lightweight graph | Build the graph with a small model, or use a LazyGraphRAG-style approach | Biggest indexing saving. |

**Recommended approach:** build and measure in layers, not the full diagram at once.

1. Dense retrieval baseline.
2. Add BM25 with RRF, then the reranker. This gives the biggest accuracy gain per cost.
3. Add the router and a semantic cache.
4. Add the agentic loop with a small grader model.
5. Add the graph last, only for the query types where the ablation shows it helps.

Log tokens and dollars per stage in Langfuse at each step, and plot accuracy against cost. That curve is the "advanced RAG" lesson.

I skipped any check of repo stars, licenses or maintenance, and I didn't read the star counts or code in the GitHub repos themselves. Every search result was a summary, and the figures from secondary sites (the 1000x graph cost gap and any dollar savings) are unverified.

## Sources

- [NirDiamant/rag_techniques](https://github.com/NirDiamant/rag_techniques)
- [ofermend/RAG_Techniques](https://github.com/ofermend/RAG_Techniques)
- [awesome-llm-apps advanced RAG](https://mintlify.com/Shubhamsaboo/awesome-llm-apps/rag/advanced-techniques)
- [Corrective agentic hybrid RAG paper](https://arxiv.org/pdf/2607.24663)
- [LazyGraphRAG (Microsoft Research)](https://www.microsoft.com/en-us/research/blog/lazygraphrag/)
- [GraphRAG costs explained (Microsoft)](https://techcommunity.microsoft.com/blog/azure-ai-services-blog/graphrag-costs-explained-what-you-need-to-know/4207978)
- [GraphRAG vs vector RAG (DEV)](https://dev.to/saurabh_naik_b213f3bbeafe/graphrag-vs-vector-rag-when-the-knowledge-graph-pays-for-itself-3386)
- [AWS query-aware compression](https://aws.amazon.com/blogs/machine-learning/reduce-rag-costs-on-amazon-bedrock-with-query-aware-compression/)
- [Redis token optimization](https://redis.io/blog/llm-token-optimization-speed-up-apps/)
- [Grounded cache routing](https://arxiv.org/pdf/2605.27494)
- [Adaptive compression for edge RAG](https://arxiv.org/pdf/2608.19535)
- [Cost optimization notes](https://atypicalesper.github.io/dev-atlas/ai/08-ai-in-production/04-cost-optimization)
