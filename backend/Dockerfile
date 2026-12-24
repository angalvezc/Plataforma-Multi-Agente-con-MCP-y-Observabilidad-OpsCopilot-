FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/models

RUN useradd --create-home app && mkdir -p /app/data /data /opt/models && chown app /app/data /data /opt/models
WORKDIR /app

# PyTorch for CPU only: the default Linux build includes several GB of GPU libraries.
RUN pip install --no-cache-dir torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

USER app

# The default model of app/config.py. In the image, so the first start does not download it.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')"

COPY app ./app
COPY data/docs ./data/docs

# Everything that must survive the container goes in the /data volume.
ENV DATABASE_URL=sqlite:////data/opscopilot.db \
    CHROMA_DIR=/data/chroma \
    CHECKPOINTS_PATH=/data/checkpoints.db
VOLUME /data
EXPOSE 8000

# seed does nothing if there is already data. The documents are indexed on every start.
CMD ["sh", "-c", "python -m app.db.seed && python -m app.rag.ingest && exec python -m uvicorn app.main:app --host 0.0.0.0"]
