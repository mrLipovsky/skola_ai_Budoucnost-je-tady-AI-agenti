# The incident service as a container image: the alert receiver, the watcher and the agent.
#   docker build -t localhost/sre-incidents:1.0 service

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. the dependencies - this layer stays cached while only the code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. the agent, its runbooks and the web server
COPY *.py ./
COPY skills/ ./skills/

# 3. run as a normal user, not as root
RUN useradd --uid 10001 --no-create-home sre
USER 10001

# without Kubernetes: a SQLite file in /tmp. The cluster sets a Postgres URL instead.
ENV DATABASE_URL=sqlite:////tmp/incidents.sqlite

EXPOSE 8000
CMD ["/app/.venv/bin/python", "server.py"]
