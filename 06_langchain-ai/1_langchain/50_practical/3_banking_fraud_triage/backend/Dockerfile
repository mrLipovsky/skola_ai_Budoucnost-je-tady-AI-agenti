# The fraud triage agent as a container image. ONE image, two commands:
#   the CronJob runs   python night_run.py      (starts, triages, exits)
#   the fraud queue    uvicorn server:app        (a web server that keeps running)
#
#   docker build -t localhost/fraud-backend:1.0 backend

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. the dependencies - this layer stays cached while only the code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. the agent, the night run, the web server and the bank's data
COPY *.py ./
COPY data/ ./data/

# 3. run as a normal user, not as root
RUN useradd --uid 10001 --no-create-home agent
USER 10001

# without Kubernetes: a SQLite file in /tmp. The cluster sets a Postgres URL instead.
ENV CHECKPOINT_URL=sqlite:////tmp/checkpoints.sqlite

EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
