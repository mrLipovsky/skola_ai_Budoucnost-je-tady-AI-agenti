# The exceptions desk as ONE container image, for two kinds of pods:
#   the API (the default CMD)  and  the worker (k8s/worker.yaml sets the celery command).
# Same code, same graph - only the command differs.
#   docker build -t localhost/logistics-backend:1.0 backend

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. the dependencies - this layer stays cached while only the code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. the graph, the API, the worker and the freight data
COPY *.py ./
COPY data/ ./data/

# 3. run as a normal user, not as root
RUN useradd --uid 10001 --no-create-home agent
USER 10001

# without Kubernetes: SQLite files in /tmp. The cluster sets Postgres URLs instead.
ENV CHECKPOINT_URL=sqlite:////tmp/checkpoints.sqlite \
    EVENTS_URL=sqlite:////tmp/events.sqlite

# the API: a web server that keeps running
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
