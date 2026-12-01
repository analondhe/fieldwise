FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
# Demo recordings and sample PDFs (ADR 0025); used only when FIELDWISE_DEMO is set.
COPY demo ./demo
RUN uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH" \
    FIELDWISE_DATA_DIR=/data
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=10 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
# One process only: the extraction worker thread lives inside it (ADR 0014).
CMD ["uvicorn", "--factory", "fieldwise.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
