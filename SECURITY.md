# Security policy

Please report vulnerabilities privately through GitHub: **Security -> Report a vulnerability** on this repository. Do not open a public issue for them.

Running this project:

- Answers are generated from retrieved regulatory text and are not legal advice; check the cited source. The LLM key is read from the environment (`LLM_API_KEY` or `OPENROUTER_API_KEY`); never commit it. The public demo runs on a free tier, so do not submit private data to it.
- Secrets (API keys, tokens) belong in environment variables, never in the repository. CodeQL and Dependabot are enabled on this repository.
