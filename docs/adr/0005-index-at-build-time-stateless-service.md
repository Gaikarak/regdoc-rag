# ADR 0005: Build the index at image build time; keep the service stateless

**Status**: accepted

**Context.** Target host is a free-tier container with cold starts and no persistent disk.

**Decision.** `scripts/build_index.py` runs in the Docker build; the runtime image contains an immutable index and the service holds no mutable state besides in-memory counters and the rate-limit buckets. The embedding model is prefetched in the build; if that fails the build indexes with the hash embedder instead.

**Consequences.** A cold start reads about 200 KB of files rather than embedding the corpus. Any number of replicas can serve identical results. Re-indexing is a redeploy, which is the right unit for versioned regulatory text.
