# Single-container image for a public live demo (Render, Hugging Face Spaces, Fly.io, ...).
# Builds the React app, installs the API, downloads the dataset, trains the
# model, and serves everything from one FastAPI process.

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 MODDESK_DEMO=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
RUN mkdir -p data models && python -c "import urllib.request; urllib.request.urlretrieve('https://raw.githubusercontent.com/t-davidson/hate-speech-and-offensive-language/master/data/labeled_data.csv', 'data/davidson_labeled_data.csv')"
WORKDIR /app/backend
RUN python -m scripts.train_initial
COPY --from=web /web/dist /app/frontend/dist
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
