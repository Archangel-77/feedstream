FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --upgrade pip && pip install .

EXPOSE 8080

# Render and similar PaaS providers inject PORT; Fly does not, so default to 8080.
CMD ["sh", "-c", "uvicorn feedstream.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
