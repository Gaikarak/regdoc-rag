# ADR 0002: Pluggable embedder with a dependency-free default

**Status**: accepted

**Context.** Real embeddings need a model download; tests and CI should not.

**Decision.** `Embedder` is a two-method protocol. `HashEmbedder` (signed feature hashing over stems and bigrams) is the default; `FastEmbedder` (ONNX bge-small via fastembed, no torch) is selected with `EMBEDDER=fast`. The index records the embedder name in `meta.json`, and loading with a different embedder is an error, not a silent mismatch. If the model is unavailable at runtime the service rebuilds the index with the hash embedder.

**Consequences.** CI is fast and deterministic; production gets real semantics. Calibration is stored per embedder name because cosine scales differ (hash: 0.13 to 0.41, bge: 0.64 to 0.80 between unanswerable and answerable medians).
