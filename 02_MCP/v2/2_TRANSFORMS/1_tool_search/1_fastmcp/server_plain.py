"""60 tools, NO transform. Every client sees all 60 in tools/list."""

from catalogue import build

mcp = build("catalogue-plain")

if __name__ == "__main__":
    mcp.run(show_banner=False)
