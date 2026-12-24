# The grid analyst as a container image - the image of every Job.
#   docker build -t localhost/grid-analyst:1.0 agent
#
# This image runs the AGENT. The model's Python runs elsewhere: in the sandbox
# image (../sandbox/Dockerfile), one Pod per analysis.

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# 1. the dependencies - this layer stays cached while only the code changes
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2. the agent - no data: the Job fetches it from the backend (INPUT_URL)
COPY *.py expected.json ./

# 3. run as a normal user, not as root
RUN useradd --uid 10001 --no-create-home analyst
USER 10001

# one run = one question, then the process exits
CMD ["/app/.venv/bin/python", "main.py"]
