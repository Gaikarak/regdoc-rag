# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

- New interface: a dark, live 3D view built with three.js, in the look shared with [relapse](https://github.com/Gaikarak/relapse). The library and font are served from this origin, so the content security policy stays strict.
- Responses are compressed, and vendored files are cached for a week.
- `GET /api/map` lists every section and the sections it cites. The view draws it and lights the pages an answer came from.
- Any section can be read in full by clicking its page or its number.
- 38 tests.

## [0.1.0]

- Regulatory-document RAG with cited answers, a retrieval evaluation set and a live demo.
- Ruff lint and format gates in CI; verbose test run (36 passed) recorded in `docs/proof/test-run.txt`.
- Loop variable tidy in `regdoc/answer.py`.
- Dependabot, CodeQL, security policy, contributing guide, templates and pre-commit added.
