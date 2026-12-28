"""A realistic case: the quality filters behind the FineWeb dataset.

Runs four published filters from datatrove, in the order FineWeb's own pipeline
uses them, on raw English web pages (C4 "en.noclean"). Nothing is simulated. The
order is chosen on one set of pages and timed on another, in a fresh process per
timing.

Two things differ from the real pipeline. Its earlier URL and language steps are
left out. And C4's filter also edits the text it passes on; here every filter
gets the original text, because checks have to be read-only.

    uv run --group bench benchmarks/web_text.py path/to/c4-train.*.json.gz

Add --without=fineweb_quality to leave a filter out.
"""

import gzip
import json
import statistics
import subprocess
import sys
from itertools import islice
from time import perf_counter

from datatrove.data import Document
from datatrove.pipeline.filters import (
    C4QualityFilter,
    FineWebQualityFilter,
    GopherQualityFilter,
    GopherRepetitionFilter,
)

from predicate_profiler import checks, profile

PROFILED, FRESH, REPEATS = 2000, 2500, 3

FILTERS = {
    "gopher_repetition": GopherRepetitionFilter(),
    "gopher_quality": GopherQualityFilter(),
    "c4_quality": C4QualityFilter(filter_no_terminal_punct=False),
    "fineweb_quality": FineWebQualityFilter(),
}


def as_check(name, text_filter):
    def run(text):
        # These filters return True, or False with a reason.
        return text_filter.filter(Document(text=text, id="")) is True

    run.__name__ = name
    return run


CHECKS = {name: as_check(name, f) for name, f in FILTERS.items()}


def read(path, count):
    pages = []
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        for line in islice(lines, count):
            pages.append(json.loads(line)["text"])
    return pages


def group_of(names):
    return checks(*(CHECKS[name] for name in names), name="keep_page")


def time_order(path, names):
    """Seconds per page over the fresh pages, after warming up on the others."""
    pages = read(path, PROFILED + FRESH)
    group = group_of(names)
    for page in pages[:300]:
        all(group(page))
    start = perf_counter()
    kept = sum(all(group(page)) for page in pages[PROFILED:])
    return {"seconds": (perf_counter() - start) / FRESH, "kept": kept}


def main():
    path, *names = sys.argv[1:]
    left_out = {name.removeprefix("--without=") for name in names if name.startswith("--")}
    if names and not left_out:
        print(json.dumps(time_order(path, names)))
        return

    pages = read(path, PROFILED + FRESH)
    group = group_of([name for name in FILTERS if name not in left_out])
    for page in pages[-200:]:  # load the tokenizers before timing anything
        all(group(page))
    result = profile(all, group, pages[:PROFILED])
    print(result, file=sys.stderr)

    orders = {
        "current": [c.__name__ for c in group.parts],
        "suggested": [c.__name__ for c in result.best.parts],
    }
    runs = {name: [] for name in orders}
    for _ in range(REPEATS):
        for name, order in orders.items():
            command = [sys.executable, __file__, path, *order]
            output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
            runs[name].append(json.loads(output))
    assert len({run["kept"] for each in runs.values() for run in each}) == 1
    seconds = {name: [run["seconds"] for run in each] for name, each in runs.items()}
    median = {name: statistics.median(each) for name, each in seconds.items()}
    print(
        json.dumps(
            {
                "orders": orders,
                "predicted_saving": result.saving,
                "measured_saving": 1 - median["suggested"] / median["current"],
                "ms_per_page": {n: [s * 1000 for s in each] for n, each in seconds.items()},
                "predicted_ms": {
                    "current": result.current_seconds * 1000,
                    "suggested": result.best_seconds * 1000,
                },
                "kept": runs["current"][0]["kept"],
                "pages": FRESH,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
