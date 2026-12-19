FROM node:22-slim AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY fixtures/ /app/fixtures/
COPY frontend/ .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt 'livekit-agents[gnani,silero]~=1.9' -c constraints.txt
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web /app/frontend frontend/
COPY backend/ backend/
COPY fixtures/ fixtures/
COPY scripts/ scripts/
COPY deploy/ deploy/
ENV NEXT_TELEMETRY_DISABLED=1 PYTHONUNBUFFERED=1
RUN useradd --create-home app
USER app
CMD ["bash", "deploy/heroku-web.sh"]
