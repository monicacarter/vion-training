# ── Stage 1: build the React frontend ───────────────────────────────────────
FROM node:20-alpine AS frontend
WORKDIR /fe
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ── Stage 2: Python backend that also serves the built frontend ─────────────
FROM python:3.12-slim
# Lay the repo out exactly like local so the default config paths resolve:
#   /app/Training_Library.xlsx, /app/Master_Prompt.md, /app/frontend/dist
WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ /app/backend/
COPY Training_Library.xlsx Master_Prompt.md /app/
COPY --from=frontend /fe/dist /app/frontend/dist

# Hosts (Render/Railway/Fly) inject $PORT; default to 8000 locally.
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
