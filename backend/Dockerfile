FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend

COPY backend/pyproject.toml ./
COPY backend/clearpath ./clearpath
RUN pip install --no-cache-dir .

COPY backend/scripts ./scripts
COPY data/reference /app/data/reference
COPY data/samples /app/data/samples
COPY data/demo /app/data/demo

# Runs as root: hosted disks and existing volumes for /app/uploads are usually root-owned.
ENV UPLOAD_DIR=/app/uploads

EXPOSE 8000
# Hosts such as Render and Railway set PORT; locally it is 8000.
CMD ["sh", "-c", "uvicorn clearpath.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
