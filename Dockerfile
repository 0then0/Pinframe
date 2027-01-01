ARG PYTHON_VERSION=3.13
FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ .
RUN npm run build

FROM python:${PYTHON_VERSION}-slim-trixie AS base
COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
RUN apt-get update && apt-get install -y --no-install-recommends libgdal36 libgeos-c1v5 \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home pinframe
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
RUN mkdir -p /app/media /app/staticfiles && chown pinframe /app/media /app/staticfiles

FROM base AS dev
RUN uv sync --frozen && chown pinframe /app
COPY --chown=pinframe backend/ .
USER pinframe
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

FROM base AS production
COPY backend/ .
COPY --from=ui /ui/dist /app/ui
USER pinframe
RUN DJANGO_ENV=development python manage.py collectstatic --noinput
CMD ["gunicorn","config.wsgi","--bind=0.0.0.0:8000","--threads=4","--timeout=45"]
