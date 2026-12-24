# The shop's MCP server as a container image - the part the SHOP owns and runs.
#   docker build -t localhost/shop-store-mcp:1.0 store_mcp_server

FROM ghcr.io/astral-sh/uv:0.11.15-python3.12-trixie-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY server.py products.json ./

RUN useradd --uid 10001 --no-create-home store
USER 10001

# MCP over HTTP on 0.0.0.0, so other pods can reach http://store:8020/mcp
ENV HOST=0.0.0.0 PORT=8020 FASTMCP_LOG_LEVEL=WARNING
EXPOSE 8020
CMD ["/app/.venv/bin/python", "server.py", "--http"]
