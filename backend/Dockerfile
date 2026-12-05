FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY data data
WORKDIR /app/backend
# Train the first model at build time if none was copied in.
COPY models /app/models
RUN [ -f /app/models/v1/meta.json ] || python -m scripts.train_initial
EXPOSE 8000
CMD ["sh", "-c", "python -m scripts.create_users && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
