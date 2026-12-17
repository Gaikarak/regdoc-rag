# ADR 0003: Cross-reference graph evidence gets reserved slots, not a score bonus

**Status**: accepted

**Context.** Regulations cite each other ("as required by § 211.192"). A graph of those links should recover answers that share no vocabulary with the question.

**First attempt.** Add graph neighbours as a third list in Reciprocal Rank Fusion. Measured result (62-question eval, bge-small): MRR fell from 0.93 (hybrid) to **0.58**, because neighbours of the top hits outranked the correct section.

**Diagnosis.** RRF scores differ by only about 0.0003 between adjacent top ranks, so a graph contribution of 0.008 is worth roughly 25 rank positions. Any additive weight either does nothing or dominates; there is no stable middle.

**Decision.** Text relevance (BM25, dense, exact-section, rerank) owns the ordering. Graph neighbours of the best sections fill up to two *reserved* slots at the end of the top-k, capped at k/3 so small k never evicts text hits.

**Result.** MRR back to 0.93; multi-hop recall 1.00 with rerank (7 of 7 multi-hop questions), against 0.71 for keyword search alone.
