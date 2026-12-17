# ADR 0001: Offline-first, extractive by default, LLM behind a verifier

**Status**: accepted

**Context.** A regulatory assistant that hallucinates a clause is worse than none. A system that needs an API key to demo is hard to evaluate, deploy for free, or test in CI.

**Decision.** The default answerer quotes sentences from retrieved passages. An LLM is optional; when present it must return JSON sentences with citation numbers, and the verifier computes each sentence's support against the passages it cites. Uncited sentences, malformed output, provider errors, or support below 0.6 fall back to the extractive answer.

**Consequences.** Answers are less fluent but verbatim. The whole system, including the eval gate, runs without network access. Tests cover five LLM cases (grounded answer accepted; hallucinated sentence, uncited sentence, invalid JSON and provider outage each fall back).
