# The disruption assistant's web server as a container image.
#   docker build -t localhost/airline-backend:1.0 backend

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. the dependencies - this layer stays cached while only the code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. the agent, the web server and the reference data
COPY *.py ./
COPY data/ ./data/

# 3. run as a normal user, not as root
RUN useradd --uid 10001 --no-create-home agent
USER 10001

# without Kubernetes: SQLite files in /tmp. The cluster sets Postgres URLs instead.
ENV CHECKPOINT_URL=sqlite:////tmp/checkpoints.sqlite \
    BOOKINGS_URL=sqlite:////tmp/bookings.sqlite

# a web server: it starts and keeps running (a Deployment, not a Job)
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
