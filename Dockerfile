FROM python:3.10-slim

  WORKDIR /app

  ENV PYTHONDONTWRITEBYTECODE=1
  ENV PYTHONUNBUFFERED=1

  RUN pip install poetry==1.8.5

  COPY pyproject.toml poetry.lock* ./
  RUN poetry config virtualenvs.create false \
    && poetry install --only main --no-interaction --no-ansi

  COPY backend ./backend
  COPY scripts ./scripts
  COPY README.md ./README.md

  EXPOSE 8000

  CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]