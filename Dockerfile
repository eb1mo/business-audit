# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --no-create-home app
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements.txt
COPY directory.py website.py ./

# Only the one-off importer needs pyosmium and write access to the data folder.
FROM base AS importer
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-directory.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements-directory.txt
COPY build_directory.py ./
CMD ["python", "build_directory.py", "--nepal"]

FROM base AS runtime
COPY app.py audit.py CHECKLIST.md ./
COPY static ./static
USER app
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/', timeout=3)"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "3000"]
