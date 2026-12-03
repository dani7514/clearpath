FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend

COPY backend/pyproject.toml ./
COPY backend/clearpath ./clearpath
RUN pip install --no-cache-dir .

COPY backend/scripts ./scripts
COPY data/reference /app/data/reference

EXPOSE 8000
CMD ["uvicorn", "clearpath.main:app", "--host", "0.0.0.0", "--port", "8000"]
