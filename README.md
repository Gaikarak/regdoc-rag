# regdoc

[![CI](https://github.com/Gaikarak/regdoc-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/Gaikarak/regdoc-rag/actions/workflows/ci.yml)

> **Part of [concord-agent-platform](https://github.com/Gaikarak/concord-agent-platform)**: this component is composed with eight others into one durable, approval-gated agent platform ([live demo](https://concord-agent-platform.onrender.com)).

**Live demo: https://regdoc-rag.onrender.com** (free tier, so the first visit after idle takes about 50 seconds to wake)

**Ask the regulations. Get the clause.** A citation-grounded question-answering system over FDA regulations (21 CFR Parts 11, 210 and 211). Every answer quotes its source text, follows cross-references between sections, and says so when the regulations don't contain an answer.



![An answer quoting three sections, each one lit up in the rings of pages](docs/demo.jpg)

Every page in the rings is a real section, and every line between them is a real cross-reference. An answer lights the pages it was taken from. Click any page to read it.

When the regulations do not hold the answer, it says so:

![A question outside the regulations is refused](docs/demo-refusal.jpg)

## Why this is built the way it is

Regulated teams don't need a chatbot that sounds right. They need the clause, the section number, and a system that refuses to guess. So the design rules are:

1. **No uncited sentence.** Each answer sentence carries a citation, and an independent verifier checks it against the passages it cites.
2. **Abstain when the evidence isn't there.** The refusal threshold is calibrated on labelled data, not picked by feel.
3. **Follow the references.** Regulations say "as required by § 211.192" constantly. A knowledge graph of those links finds answers that live one hop away from the words in the question.
4. **Works with no model and no API key.** The default answerer is extractive. An LLM is optional, and its output is only shipped if it survives the verifier.
5. **Measure every stage.** Each retrieval stage must earn its place in an ablation table that CI re-runs on every change.

## Architecture

```mermaid
flowchart LR
  subgraph Build time
    X[eCFR XML / Markdown / PDF] --> P[structure-aware parser]
    P --> C["chunker<br/>contextual headers, stable ids"]
    C --> B[(BM25 inverted index)]
    C --> V[(dense vectors)]
    C --> G[(cross-reference graph)]
  end
  subgraph Request path
    Q[question] --> R1[BM25] & R2[dense] & R3[named section]
    R1 & R2 & R3 --> F["Reciprocal Rank Fusion"]
    F --> RR[rerank]
    RR --> S["text hits + reserved slots<br/>for graph neighbours"]
    G -.-> S
    S --> E{"evidence check<br/>(calibrated)"}
    E -- weak --> AB["abstain + nearest sections"]
    E -- ok --> A["answer: extractive, or LLM behind a verifier"]
    A --> FR["follow cited § references"]
  end
```

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Decisions and the measurements behind them: [docs/adr](docs/adr).

## Results

62 labelled questions (35 direct, 8 paraphrased, 7 multi-hop, 12 unanswerable) over 135 passages and 73 sections, embeddings `bge-small-en-v1.5`, top-6. Each row adds one stage to the one above. Abstention is scored on a held-out half of the questions; its threshold was fitted on the other half.

| Method | Recall@6 | MRR | Multi-hop recall | Cited right section | Groundedness | Refused out-of-scope | Refused a valid question | p95 ms |
|---|---|---|---|---|---|---|---|---|
| Keyword (BM25) | 0.94 | 0.92 | 0.71 | 0.96 | 1.00 | 0.83 | 0.16 | 14.5 |
| Semantic only | 0.94 | 0.94 | 0.71 | 0.96 | 0.98 | 0.83 | 0.08 | 8.2 |
| Keyword + semantic (RRF) | 0.94 | 0.93 | 0.86 | 0.98 | 1.00 | 0.83 | 0.16 | 8.1 |
| + cross-reference graph | 0.94 | 0.93 | 0.86 | 0.98 | 1.00 | 0.83 | 0.16 | 7.7 |
| **+ rerank (shipped)** | **0.98** | **0.93** | **1.00** | 0.94 | **1.00** | 0.83 | 0.12 | 10.2 |

What the table says: recall is strong everywhere on a corpus this size, and the stages that matter are the ones that handle hard questions. Multi-hop recall goes from 0.71 (keyword) to 1.00 (graph plus rerank). The full per-embedder tables are in [evals/results](evals/results), and the dataset is [evals/dataset.jsonl](evals/dataset.jsonl).

## What broke, and what I changed

* **The graph made ranking worse before it made it better.** Adding graph neighbours to the fused score dropped MRR from 0.93 to 0.58. Reciprocal-rank scores are nearly flat across the top ranks (about 0.0003 apart), so any additive bonus lets a loosely related neighbour leapfrog the right answer. Fix: text relevance keeps its order and graph neighbours get **reserved result slots**. MRR returned to 0.93. ([ADR 0003](docs/adr/0003-reserved-graph-slots.md))
* **The first abstention rule refused only 25% of out-of-scope questions.** Words the corpus had never seen ("GDPR", "ibuprofen") were treated as weak evidence instead of strong evidence against. Fix: unseen words carry maximum weight, combined with dense similarity, and the threshold is fitted on a dev split and scored on a held-out test split. ([ADR 0004](docs/adr/0004-calibrated-abstention.md))
* **Calibration overfit.** A balanced-accuracy objective on six dev examples wrongly refused 32% of valid test questions. Refusing a valid question costs users more than missing one out-of-scope question, so the objective now weights false refusals four times heavier.
* **The extractive answer ignored the reference it quoted.** A sentence like "controlled as required by § 1.6" was cited but § 1.6 never made it into the answer. The answerer now follows cited section references and quotes the target.

## Quickstart

```bash
pip install -r requirements-dev.txt
python scripts/build_index.py          # parses data/corpus, writes data/index
python -m regdoc "How long must batch production records be retained?"
uvicorn regdoc.api:app_factory --factory --port 8000     # UI at http://localhost:8000
python -m pytest -q                    # 36 tests
python -m evals.run_eval --embedder hash --gate          # the CI quality gate
```

For real semantic embeddings, `pip install -r requirements-fast.txt` and set `EMBEDDER=fast`. For LLM-drafted answers, set `OPENROUTER_API_KEY` (or `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` for any OpenAI-compatible endpoint). Without a key, answers are extractive.

## Deploy on Render (free tier)

1. Push this repo to GitHub, then in Render choose **New, Blueprint** and select it. [render.yaml](render.yaml) defines the service.
2. The Dockerfile builds the index at image build time, so cold starts only read files.
3. Optional: add `OPENROUTER_API_KEY` in the Render dashboard. Nothing secret is stored in git or the image.

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/ask` | `{question, mode?, k?}` returns the answer, citations, retrieved passages and per-stage timings |
| `GET /api/section/{doc}/{sec}` | full text of a section plus what it cites and what cites it |
| `GET /api/map` | every section and the sections it cites, which is what the 3D view draws |
| `GET /api/eval` | the evaluation results shown in the UI |
| `GET /health`, `GET /metrics` | health with index stats; Prometheus metrics |

Requests are validated, rate-limited per client (token bucket), and served with a strict Content-Security-Policy.

## Data

Source text is the US Code of Federal Regulations, Title 21, from [eCFR](https://www.ecfr.gov) (point-in-time 2026-12-15). It is a US government work in the public domain. Answers quote regulation text and are not legal advice; always check the current official text.

## Evidence

- [Recorded local test run](docs/proof/test-run.txt) with the environment header: 38 passed.

<a href="https://github.com/Gaikarak"><img src="docs/signature.svg" alt="Designed and developed by Ak" width="260"></a>
