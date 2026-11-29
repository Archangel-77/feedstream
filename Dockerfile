FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src
# Migrations are part of the runtime image: Fly runs them as a release_command,
# Render runs them from the start command (RUN_MIGRATIONS_ON_START).
COPY alembic.ini ./
COPY alembic ./alembic

RUN pip install --upgrade pip && pip install .

EXPOSE 8080

# Render and similar PaaS providers inject PORT; Fly does not, so default to 8080.
# RUN_MIGRATIONS_ON_START is for platforms without a pre-deploy hook, and is safe
# because `alembic upgrade head` is idempotent (single instance only).
CMD ["sh", "-c", "if [ \"$RUN_MIGRATIONS_ON_START\" = \"true\" ]; then alembic upgrade head || exit 1; fi; exec uvicorn feedstream.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
