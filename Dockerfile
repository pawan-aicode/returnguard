FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    EXPLANATION_MODE=template \
    RETURNGUARD_DB_PATH=/tmp/returnguard.db \
    HF_HOME=/tmp/huggingface \
    PORT=7860

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the MiniLM embedding model so first request is fast.
# CPU only. No Ollama and no LLM key are needed in the container.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')"

COPY app ./app
COPY eval ./eval
COPY README.md .

# Hugging Face Spaces runs containers as user 1000.
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app /tmp
USER appuser

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','7860')+'/health', timeout=4)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
