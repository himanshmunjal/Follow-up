FROM node:22-slim
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json frontend/
WORKDIR /app/frontend
RUN npm ci
COPY fixtures/ /app/fixtures/
COPY frontend/ .
ENV API_INTERNAL=http://api:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build
USER node
CMD ["npm","start"]
