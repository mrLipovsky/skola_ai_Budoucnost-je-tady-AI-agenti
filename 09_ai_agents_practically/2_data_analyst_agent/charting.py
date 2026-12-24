"""Turn a result set into a chart, when that makes sense.

Every decision here is made by looking at the DATA, not by asking a model. The
rule is simple enough to state in one line: if the result is one label column
and one or more numeric columns, and there are between 2 and 30 rows, it is a
bar chart. Otherwise there is no chart, which is a perfectly good outcome - a
single number does not need a picture.
"""

from pathlib import Path

import matplotlib

# Agg: render to a file, never try to open a window. Without this, running
# this lesson over SSH or from a cron job hangs or crashes on the display.
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

CHART_DIR = Path(__file__).parent / "charts"


def _slug(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text[:50]]
    return "".join(keep).strip("-").replace("--", "-") or "chart"


def plot_if_possible(columns: list[str], rows: list[tuple], question: str) -> str | None:
    """Return the path to a written PNG, or None if a chart would not help."""
    if len(columns) < 2 or not (2 <= len(rows) <= 30):
        return None

    labels = [str(r[0]) for r in rows]
    try:
        values = [float(r[1]) for r in rows]
    except (TypeError, ValueError):
        # Second column is not numeric - not a chartable shape.
        return None

    CHART_DIR.mkdir(exist_ok=True)
    path = CHART_DIR / f"{_slug(question)}.png"

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(labels, values, color="#3b6ea5")
    ax.set_ylabel(columns[1].replace("_", " "))
    ax.set_title(question, fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)

    # Rotate labels only when they would collide - long category names at 0
    # degrees turn into an unreadable smear.
    if max(len(l) for l in labels) > 6:
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")

    # Value labels: a bar chart someone has to squint at against a gridline is
    # a chart that gets screenshotted and then argued about.
    ax.bar_label(bars, fmt="%.0f", padding=2, fontsize=8)

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)
