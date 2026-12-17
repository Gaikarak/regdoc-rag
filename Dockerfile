FROM python:3.11-slim
WORKDIR /app
# No model key is baked in; OPENROUTER_API_KEY / LLM_* are read at run time only. Without one the app answers extractively.
ENV PYTHONUNBUFFERED=1 PORT=8000 EMBEDDER=fast FASTEMBED_CACHE_PATH=/models

COPY requirements.txt requirements-fast.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# Prefetch the small ONNX embedder at build time. If it cannot be fetched the index is built with the hash embedder instead.
RUN (pip install --no-cache-dir -r requirements-fast.txt && python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')") \
    || (echo "fastembed unavailable: falling back to hash embedder" && echo hash > /tmp/embedder)

COPY regdoc ./regdoc
COPY scripts ./scripts
COPY data ./data
COPY evals ./evals
# Build the index once, at image build time: cold starts read files, they never embed 135 passages.
RUN if [ -f /tmp/embedder ]; then EMBEDDER=hash python scripts/build_index.py; else python scripts/build_index.py; fi
RUN useradd -m app && chown -R app /app /models 2>/dev/null; true
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health')"
CMD ["sh", "-c", "uvicorn regdoc.api:app_factory --factory --host 0.0.0.0 --port ${PORT}"]
