# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FIELDNOTE_DATA=/app/data
WORKDIR /app
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --no-create-home app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements.txt

RUN mkdir -p /app/data /app/data/screenshots \
    && chown -R app:app /app/data

COPY directory.py website.py ./

FROM base AS importer
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-directory.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements-directory.txt
COPY build_directory.py ./
CMD ["python", "build_directory.py", "--nepal"]

FROM base AS runtime
COPY app.py CHECKLIST.md ./
COPY engine ./engine
COPY static ./static
RUN chown -R app:app /app
USER app
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/', timeout=3)"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "3000"]
