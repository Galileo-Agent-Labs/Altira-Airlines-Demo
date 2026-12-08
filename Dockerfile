# Altira Assist backend (FastAPI). Railway builds this for the backend service; settings come
# from the service's variables, never from a copied .env.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app

COPY backend/requirements.lock backend/requirements.lock
RUN pip install --no-cache-dir --no-deps -r backend/requirements.lock

COPY backend backend
COPY scripts scripts
COPY prompts prompts

# One instance only: open chats live in memory.
CMD ["sh", "-c", "uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
