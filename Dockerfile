# syntax=docker/dockerfile:1
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ARG REQUIREMENTS=requirements.txt
COPY requirements*.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --timeout 120 --retries 5 -r "$REQUIREMENTS"
RUN useradd --create-home --uid 10001 app \
    && mkdir /app/data \
    && chown app:app /app/data
COPY src ./src
COPY dashboard/web ./dashboard/web
USER app
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=4s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=3)"
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8080"]
