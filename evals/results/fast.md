### Evaluation: 62 questions (50 answerable, 12 not), 21 CFR Part 11, 21 CFR Part 210, 21 CFR Part 211, embedder `bge-small-en-v1.5`, k=6

| Method | Recall@6 | MRR | Multi-hop recall | Cited right section | Groundedness | Abstained when it should | Wrongly abstained | p95 ms |
|---|---|---|---|---|---|---|---|---|
| bm25 | 0.94 | 0.92 | 0.71 | 0.96 | 1.00 | 0.83 | 0.16 | 14.5 |
| vector | 0.94 | 0.94 | 0.71 | 0.96 | 0.98 | 0.83 | 0.08 | 8.2 |
| hybrid | 0.94 | 0.93 | 0.86 | 0.98 | 1.00 | 0.83 | 0.16 | 8.1 |
| hybrid+graph | 0.94 | 0.93 | 0.86 | 0.98 | 1.00 | 0.83 | 0.16 | 7.7 |
| hybrid+graph+rerank | 0.98 | 0.93 | 1.00 | 0.94 | 1.00 | 0.83 | 0.12 | 10.2 |
