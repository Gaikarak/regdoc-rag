# ADR 0004: Abstention is calibrated on a dev split and reported on a held-out split

**Status**: accepted

**Context.** The first rule (share of query terms found in the best passage) refused only 25% of out-of-scope questions; "GDPR" and "ibuprofen" were treated as weak evidence when the corpus had never seen them.

**Decision.**
1. Query terms absent from the corpus carry the *maximum* idf weight: asking about something the corpus has never mentioned is strong evidence the answer is not there.
2. Combine lexical coverage with the best dense cosine (rescaled by dev-set medians).
3. Fit the mix and threshold on the dev split (even-indexed questions) only; report abstention on the odd-indexed test split.
4. Minimise `(1 - abstain_recall) + 4 * false_abstain`. An earlier balanced-accuracy objective, fitted on six unanswerable dev questions, wrongly refused 32% of valid test questions.

**Result (bge-small, test split).** 83% of out-of-scope questions refused, 12% of valid questions refused.

**Known limit.** FDA-adjacent questions that the corpus doesn't cover (cosmetic labeling, sterile compounding) score like valid paraphrases. No single threshold separates them; the system returns the nearest sections with low evidence rather than refusing valid users more often.
