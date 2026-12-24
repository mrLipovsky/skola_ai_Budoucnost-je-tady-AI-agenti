# uv's own image: it brings the Python runtime and the resolver, and it caches
# dependency installs separately from your source.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# Dependencies first, source second. Docker caches per layer, so editing app.py
# does not re-resolve and re-download every wheel - which is the difference
# between a 4-second rebuild and a 90-second one.
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-install-project --frozen 2>/dev/null || uv sync --no-install-project

COPY . .

ENV PATH="/app/.venv/bin:$PATH"

# The checkpoint database is the conversation history. Left inside the
# container it is destroyed on every deploy, which defeats the entire point of
# using a persistent checkpointer - mount a volume over this path.
ENV CHECKPOINT_DB=/data/checkpoints.sqlite
VOLUME ["/data"]

EXPOSE 8100

# Not `localhost` - inside a container that binds to the loopback interface and
# nothing outside can reach it.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8100"]
