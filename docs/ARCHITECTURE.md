# regdoc: system design

## 1. Problem and goals

Validation and QA engineers in regulated manufacturing need to find the governing clause for a question, see the exact text, and trust that the system will not invent one.

**Functional goals**
* Answer natural-language questions with quoted, section-addressed citations.
* Resolve questions whose answer sits in a *different* section than the one the question's words point to (cross-references).
* Refuse, and point to the nearest sections, when the corpus does not contain the answer.
* Show how each passage was found, so a reviewer can audit retrieval.

**Non-functional goals**
* Runs with no model and no key; an LLM is an optional upgrade, never a dependency.
* p95 end-to-end latency under 100 ms for retrieval plus extractive answering (measured about 10 ms in-process on the dev machine, 135 passages).
* Stateless service; cold start reads files, never embeds.
* Quality is a CI gate, not a claim.

**Non-goals**: legal advice, multi-tenant document upload, conversational memory.

## 2. Components

```mermaid
flowchart TB
  subgraph Client
    UI[web UI: question, answer, sources, retrieval ledger, eval view]
  end
  subgraph Service["FastAPI service (stateless)"]
    API[api.py: validation, rate limit, security headers]
    SVC[service.py: RagService]
    RET[retrieve.py: BM25 + dense + exact, RRF, rerank, graph slots]
    ANS[answer.py: evidence check, extractive or LLM, verifier]
    OBS[obs.py: logs, metrics, optional OTel spans]
  end
  subgraph Index["Index (read-only, built at image build time)"]
    CH[chunks.jsonl]
    VE[vectors.npy]
    META[meta.json: embedder name]
    CAL[calibration.json]
  end
  UI --> API --> SVC --> RET --> Index
  SVC --> ANS
  ANS -. optional .-> LLM[(OpenAI-compatible LLM)]
  SVC --> OBS
```

| Module | Responsibility | Why separate |
|---|---|---|
| `ingest/parse.py` | eCFR XML, Markdown, PDF into `RawSection` | new formats touch only this file |
| `ingest/chunk.py` | structure-aware chunks, stable ids, extracted `refs` | chunk identity is the contract every other layer relies on |
| `index/bm25.py`, `vector.py`, `graph.py` | three independent retrievers | each is ablatable and replaceable (Qdrant, ANN) |
| `retrieve.py` | fusion, rerank, graph slots | the only place retrieval policy lives |
| `answer.py` | evidence check, answer, verifier | the trust boundary: nothing unverified ships |
| `service.py` | one entry point for API, CLI and eval | the eval measures the production code path |

## 3. Data model

`Chunk(id, doc_id, doc_title, sec_id, section, heading, path, text, page, refs)`. The id is `doc:section#n`, stable across re-ingestion, so citations in logs and evals stay valid. `index_text` prepends the document title, section number and heading to the passage (a *contextual chunk header*), so retrieval sees where a passage lives, not only what it says.

## 4. Request path

1. **Retrieve** (about 5 to 10 ms). BM25 and dense search each return a pool of 30. If the question names a section (`§ 211.68`), those chunks join as a third list. Lists are fused with Reciprocal Rank Fusion (scale-free, so cosine and BM25 can be mixed without normalisation), then a cheap cross-feature reranker re-scores the pool.
2. **Graph slots.** The best sections' cross-reference neighbours fill up to two reserved result slots (never more than `k/3`). See ADR 0003 for why this is not an additive score.
3. **Evidence check.** `evidence = w * lexical_coverage + (1 - w) * dense_scaled`, with unseen query terms weighted at the corpus's maximum idf. Below the calibrated threshold the system abstains and offers the nearest sections.
4. **Answer.**
   * *Extractive (default)*: pick the highest-overlap sentences (relative cutoff, at most 3, at most 2 per passage), then **follow section references inside them** and quote the target.
   * *LLM (optional)*: the model returns JSON sentences with citation numbers. A sentence with no citation, unparseable JSON, a provider error, or support below the floor causes automatic fallback to extractive.
5. **Verify.** Support = share of an answer sentence's content terms found in the passages it cites. Reported per answer and used as the LLM acceptance gate.

## 5. Evaluation as part of the architecture

`evals/run_eval.py` runs the *production* `RagService` over a labelled set in five configurations (an ablation). Metrics: Recall@k, MRR, multi-hop recall (all gold sections present), cited-the-right-section, groundedness, refusal of unanswerable questions, wrongly refused valid questions, latency. Abstention is fitted on a dev split and reported on a held-out test split. CI runs the gate with the hash embedder and fails the build below `evals/thresholds.json`.

## 6. Capacity and scaling

Measured: 135 chunks, 384-dimension float32 vectors, **207 KB** index; median request 7.9 ms.

| Scale | Dense search | Action |
|---|---|---|
| up to about 10^5 chunks | brute-force matrix-vector product (estimated tens of ms), about 150 MB of vectors | current design is fine |
| 10^5 to 10^7 | ANN required | swap `VectorIndex` for Qdrant/HNSW behind the same `search()` |
| many tenants | per-tenant indexes | the service is stateless; shard by corpus id |

BM25 is an in-memory inverted index (rebuilds in milliseconds at this size); at larger scale move it to OpenSearch/Tantivy. Horizontal scaling is trivial: replicas share nothing and read the same immutable index.

## 7. Failure modes

| Failure | Behaviour |
|---|---|
| Embedding model missing at runtime | service rebuilds the index in memory with the hash embedder and keeps serving |
| Index built with a different embedder | detected via `meta.json`; refuses to load a mismatched index (no silent wrong vectors) |
| LLM provider down / malformed JSON / uncited sentence / unsupported claim | automatic fallback to extractive answer |
| Out-of-scope question | abstains, names nearest sections |
| Abuse / traffic spike | per-client token bucket, 429 with `Retry-After` |
| Bad input | pydantic validation, 422, length caps |

## 8. Security

No key in the image or the repo (`OPENROUTER_API_KEY` is runtime-only). Strict Content-Security-Policy (`default-src 'self'`, no inline script or style), `nosniff`, `no-referrer`, `frame-ancestors 'none'`. The UI builds DOM with `textContent`, never `innerHTML`. Rate limiting protects both the free-tier host and any paid LLM key.

## 9. Observability

Structured JSON log line per question (mode, abstained, evidence, support, latency); `/metrics` in Prometheus text format (counters and a latency histogram); optional OpenTelemetry spans around `ask`, `retrieve` and `answer` when an SDK is configured. The UI's "How these passages were found" ledger exposes per-passage contribution from each retriever.

## 10. Cost model

Offline mode costs nothing per question. In LLM mode cost per question is `(prompt_tokens * input_price + output_tokens * output_price)`, where the prompt is roughly the six retrieved passages (about 6 x 170 words) plus the question. Abstained questions never reach the model, so every refused out-of-scope question is also a saved call.

## 11. Trade-offs I chose on purpose

* Extractive by default: less fluent than an LLM, but every word is the regulation's own.
* Own BM25 and graph instead of libraries: small enough to read in one sitting, fully inspectable and ablatable.
* A small corpus keeps recall high everywhere, so the ablation's real signal is in multi-hop and abstention, not Recall@6.
