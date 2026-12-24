# The literature check as a container image - the image of every weekly Job.
#   docker build -t localhost/pv-check:1.0 agent

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. the dependencies - this layer stays cached while only the code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. the agents and the SOP - no papers: the Job fetches them from PubMed
COPY *.py expected.json ./
COPY skills/ ./skills/

# 3. run as a normal user, not as root
RUN useradd --uid 10001 --no-create-home pv
USER 10001

# one run = one week, then the process exits. The backend sets WEEK.
CMD ["/app/.venv/bin/python", "main.py"]
