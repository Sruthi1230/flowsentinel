FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/app/.hf-cache
WORKDIR /app

# CPU-only torch keeps the image far smaller than the default CUDA build
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements-runtime.txt .
RUN pip install -r requirements-runtime.txt

COPY pyproject.toml .
COPY src/ src/
RUN pip install .

# the embedding model for hybrid retrieval, fetched at build time so the container needs no network later
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

# graph-network weights come from git; the code-model weights are copied if present, else downloaded
COPY scripts/fetch_models.py scripts/fetch_models.py
COPY artifacts/ artifacts/
RUN python scripts/fetch_models.py

COPY data/synthetic/vocab.json data/synthetic/vocab.json
COPY examples/ examples/
COPY app/ app/

EXPOSE 8000 8501
CMD ["uvicorn", "flowsentinel.api:app", "--host", "0.0.0.0", "--port", "8000"]