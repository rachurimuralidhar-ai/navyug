# Merge Empire Backend — Production Dockerfile
FROM python:3.12-slim

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# App user
RUN useradd --create-home --shell /bin/bash app
WORKDIR /home/app

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY app/ ./app/
COPY alembic.ini ./alembic.ini
COPY alembic/ ./alembic/

# Permissions
RUN chown -R app:app /home/app

USER app

# Run migrations + start
CMD alembic upgrade head && uvicorn app:create_app --factory --host 0.0.0.0 --port 8000
