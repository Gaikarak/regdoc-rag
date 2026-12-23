"""HTTP API. Thin by design: validation, rate limiting, headers. All logic lives in RagService."""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .obs import METRICS
from .retrieve import MODES, RetrieveConfig
from .service import RagService

ROOT = Path(__file__).resolve().parents[1]
WEB = Path(__file__).parent / "web"


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    mode: str = "hybrid+graph+rerank"
    k: int = Field(default=6, ge=1, le=12)


class RateLimiter:
    """Token bucket per client IP. A public demo with an optional paid LLM key must not be an open tap."""

    def __init__(self, per_minute: int = 30, clock=time.monotonic):
        self.rate, self.cap, self.clock = per_minute / 60.0, float(per_minute), clock
        self.b: dict[str, tuple[float, float]] = {}

    def allow(self, key: str) -> tuple[bool, float]:
        now = self.clock()
        tokens, last = self.b.get(key, (self.cap, now))
        tokens = min(self.cap, tokens + (now - last) * self.rate)
        if tokens >= 1:
            self.b[key] = (tokens - 1, now)
            return True, 0.0
        self.b[key] = (tokens, now)
        if len(self.b) > 10_000:  # bound memory
            self.b.clear()
        return False, (1 - tokens) / self.rate


CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)


def create_app(service: RagService | None = None, rate_per_minute: int | None = None) -> FastAPI:
    app = FastAPI(title="regdoc", version="1.0.0", docs_url="/api/docs", redoc_url=None)
    state = {"svc": service}
    limiter = RateLimiter(rate_per_minute or int(os.environ.get("RATE_LIMIT_PER_MIN", "30")))

    def svc() -> RagService:
        if state["svc"] is None:
            state["svc"] = RagService.from_dir()
        return state["svc"]

    @app.middleware("http")
    async def headers(request: Request, call_next):
        rid = request.headers.get("x-request-id", uuid.uuid4().hex[:12])
        resp = await call_next(request)
        cache = "public, max-age=604800" if request.url.path.startswith("/static/vendor/") else "no-store"
        resp.headers.update(
            {
                "X-Request-ID": rid,
                "Content-Security-Policy": CSP,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": resp.headers.get("Cache-Control", cache),
            }
        )
        return resp

    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.get("/health")
    def health():
        s = svc()
        return {
            "status": "ok",
            "index": s.corpus.stats(),
            "llm": s.answerer.llm.name if s.answerer.llm else None,
        }

    @app.get("/api/stats")
    def stats():
        s = svc()
        docs = sorted({(c.doc_id, c.doc_title) for c in s.corpus.chunks})
        return {
            **s.corpus.stats(),
            "documents": [{"id": i, "title": t} for i, t in docs],
            "modes": list(MODES),
            "llm": s.answerer.llm.name if s.answerer.llm else None,
        }

    @app.post("/api/ask")
    def ask(req: AskRequest, request: Request):
        ip = (
            request.headers.get("x-forwarded-for", request.client.host if request.client else "?")
            .split(",")[0]
            .strip()
        )
        ok, wait = limiter.allow(ip)
        if not ok:
            METRICS.inc("rate_limited")
            return JSONResponse(
                {"detail": "Too many questions. Try again shortly."},
                status_code=429,
                headers={"Retry-After": str(int(wait) + 1)},
            )
        if req.mode not in MODES:
            raise HTTPException(422, f"mode must be one of {list(MODES)}")
        return svc().ask(req.question, RetrieveConfig(mode=req.mode, k=req.k)).model_dump()

    @app.get("/api/section/{doc_id}/{sec_id}")
    def section(doc_id: str, sec_id: str):
        s = svc()
        chunks = [
            s.corpus.chunks[i] for i in s.corpus.by_sec.get(sec_id, []) if s.corpus.chunks[i].doc_id == doc_id
        ]
        if not chunks:
            raise HTTPException(404, "Section not found in the index.")
        c0 = chunks[0]
        out_, in_ = s.corpus.graph.neighbours(sec_id)
        return {
            "doc_id": doc_id,
            "doc_title": c0.doc_title,
            "section": c0.section,
            "heading": c0.heading,
            "text": "\n".join(c.text for c in chunks),
            "cites": sorted(out_),
            "cited_by": sorted(in_),
        }

    @app.get("/api/map")
    def section_map():
        """Every section and the sections it cites, which is what the 3D view draws."""
        corpus = svc().corpus
        first = {}
        for c in corpus.chunks:
            first.setdefault(c.sec_id, c)
        return [
            {
                "id": sec_id,
                "doc_id": c.doc_id,
                "section": c.section,
                "heading": c.heading,
                "group": c.path[1] if len(c.path) > 1 else "",
                "passages": len(corpus.by_sec[sec_id]),
                "cites": sorted(corpus.graph.neighbours(sec_id)[0]),
            }
            for sec_id, c in first.items()
        ]

    @app.get("/api/eval")
    def eval_results():
        d = ROOT / "evals" / "results"
        p = next((d / n for n in ("fast.json", "hash.json") if (d / n).exists()), None)
        if p is None:
            raise HTTPException(404, "No evaluation results yet. Run: python -m evals.run_eval")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/api/samples")
    def samples():
        p = ROOT / "data" / "corpus" / "samples.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics():
        return METRICS.prometheus()

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    app.mount("/static", StaticFiles(directory=WEB), name="static")
    return app


def app_factory() -> FastAPI:  # uvicorn regdoc.api:app_factory --factory
    return create_app()
