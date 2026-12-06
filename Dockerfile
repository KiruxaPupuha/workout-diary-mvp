FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DB_PATH=/var/data/workouts.db
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py stats.py schema.sql ./
COPY docs ./docs
RUN mkdir -p /var/data
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000}"]
