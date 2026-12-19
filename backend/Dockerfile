FROM python:3.11-slim AS api
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt
COPY backend/ backend/
COPY fixtures/ fixtures/
COPY scripts/ scripts/
RUN useradd --create-home app && mkdir runtime && chown app runtime
USER app
CMD ["sh","-c","alembic -c backend/alembic.ini upgrade head && uvicorn backend.api:app --host 0.0.0.0 --no-access-log --timeout-keep-alive 75"]
FROM api AS voice
USER root
RUN pip install --no-cache-dir 'livekit-agents[gnani,silero]~=1.9' -c constraints.txt
USER app
RUN python -m backend.workers.voice download-files
CMD ["python","-m","backend.workers.voice","start"]
