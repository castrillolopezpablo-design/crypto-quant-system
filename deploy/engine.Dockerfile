# Imagen del motor (API y worker). Contexto de build: raíz del repositorio.
ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 CQS_ROOT=/app
WORKDIR /app

COPY engine/pyproject.toml engine/pyproject.toml
COPY engine/cqs engine/cqs
RUN pip install ./engine && useradd --system --uid 10001 --no-create-home cqs

COPY config config

USER cqs
# Por defecto la API; el worker cambia el comando en docker-compose.
CMD ["uvicorn", "--factory", "cqs.api.app:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
