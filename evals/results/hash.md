### Evaluation: 62 questions (50 answerable, 12 not), 21 CFR Part 11, 21 CFR Part 210, 21 CFR Part 211, embedder `hash-512`, k=6

| Method | Recall@6 | MRR | Multi-hop recall | Cited right section | Groundedness | Abstained when it should | Wrongly abstained | p95 ms |
|---|---|---|---|---|---|---|---|---|
| bm25 | 0.94 | 0.92 | 0.71 | 0.98 | 1.00 | 1.00 | 0.08 | 13.4 |
| vector | 0.92 | 0.81 | 0.86 | 0.91 | 1.00 | 0.83 | 0.08 | 12.8 |
| hybrid | 0.92 | 0.90 | 0.86 | 0.93 | 1.00 | 0.83 | 0.08 | 13.8 |
| hybrid+graph | 0.90 | 0.90 | 0.86 | 0.93 | 1.00 | 1.00 | 0.08 | 13.6 |
| hybrid+graph+rerank | 0.96 | 0.91 | 1.00 | 0.98 | 1.00 | 1.00 | 0.08 | 22.1 |
