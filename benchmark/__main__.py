"""Score predictions on a fixed synthetic fixture. No desktop access or cloud API."""

import hashlib
import json
import os
import statistics
import sys
from pathlib import Path
from time import perf_counter

from freefall.model import ModelError, ground

FIXTURE = Path(__file__).with_name("desktop.png")
IMAGE_SHA256 = "f5a9b58d501aa6632bbc3830814ca02c96469e6955fb10c6a00da81d3b5342f3"
FILES = ("Launch notes.md", "Recording.wav", "Flight plan.pdf", "Mountains.png", "Studio pack.zip")
FOLDERS = ("Downloads", "Documents", "Pictures", "Music")


def cases():
    # Half-open rectangles match the demo's actual hit zones in desk.js.
    for i, name in enumerate(FILES):
        y = 210 + 65 * i
        yield f"Select {name}", (369, y, 1089, y + 63)
    for i, name in enumerate(FOLDERS):
        y = 210 + 63 * i
        yield f"Select {name} in the sidebar", (99, y, 326, y + 54)


def inside(x, y, bounds):
    left, top, right, bottom = bounds
    return left <= x < right and top <= y < bottom


def run():
    if os.getenv("FREEFALL_LOCAL_PLANNER_MODEL"):
        raise SystemExit("Unset FREEFALL_LOCAL_PLANNER_MODEL for a single-model run.")
    png = FIXTURE.read_bytes()
    if hashlib.sha256(png).hexdigest() != IMAGE_SHA256:
        raise SystemExit("Restore the original synthetic fixture before running this test.")
    rows = []
    for task, bounds in cases():
        start = perf_counter()
        try:
            result = ground(task=task, png=png, width=1200, height=680, mode="local")
        except ModelError as exc:
            # Keep failed calls in the denominator. Stop on connection errors.
            if isinstance(exc.__cause__, OSError):
                raise SystemExit(str(exc)) from None
            row = dict(hit=False, error=str(exc))
        else:
            x, y = result["x"], result["y"]
            row = dict(x=x, y=y, hit=inside(x, y, bounds))
        row.update(task=task, ms=round((perf_counter() - start) * 1000))
        rows.append(row)
        print(f"{row['ms']:>5} ms | {'hit' if row['hit'] else 'miss'} | {task}", file=sys.stderr)
    successes = sum(row["hit"] for row in rows)
    warm = [row["ms"] for row in rows[1:] if "error" not in row]
    return dict(
        fixture=FIXTURE.name, sha256=IMAGE_SHA256, hits=successes, total=len(rows),
        first_ms=rows[0]["ms"], warm_samples=len(warm),
        warm_median_ms=statistics.median(warm) if warm else None, rows=rows
    )


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
    sys.exit(int(result["hits"] != result["total"]))
