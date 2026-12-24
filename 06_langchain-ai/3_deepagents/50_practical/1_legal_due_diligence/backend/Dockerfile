# The deal team's web server as a container image. No agent inside - the
# reviewer is its own image (../agent/Dockerfile), started as one Job per review.
#   docker build -t localhost/dd-backend:1.0 backend

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY *.py ./
COPY data/ ./data/

RUN useradd --uid 10001 --no-create-home deals
USER 10001

# without Kubernetes: a SQLite file in /tmp. The cluster sets a Postgres URL instead.
ENV DATABASE_URL=sqlite:////tmp/reviews.sqlite

EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
