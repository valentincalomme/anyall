"""The FineWeb filters as datatrove runs them, on pages with the clutter removed.

Reads English pages from the `kept` part of the public dataset
kuluruvineeth/common-crawl-20-warcs-en-te, which went through datatrove's URL
filter, Trafilatura and language filter. The four filters then run one after the
other on the same document, so the edits of the C4 filter reach the filters
after it. Compares the order of the pipeline with the fastest one, which a run over
all 24 orders found. Each order runs three times, each time in a new process.

    uv run --group bench benchmarks/extracted_pages.py kept.parquet

To see the time and the kept pages of one order, add it and the number of pages:

    uv run --group bench benchmarks/extracted_pages.py kept.parquet \
        fineweb,c4,gopher_rep,gopher_qual 1000
"""

import copy
import hashlib
import json
import random
import subprocess
import sys
from time import perf_counter

import pyarrow.parquet as pq
from datatrove.data import Document
from datatrove.pipeline.filters import (
    C4QualityFilter,
    FineWebQualityFilter,
    GopherQualityFilter,
    GopherRepetitionFilter,
)
from datatrove.pipeline.filters.base_filter import get_filter_result
from results import save

PAGES, REPEATS = 5000, 3
ORDERS = {
    "as in the pipeline": "gopher_rep,gopher_qual,c4,fineweb",
    "fastest": "fineweb,gopher_rep,gopher_qual,c4",
}


def english_pages(path, count, seed=0):
    rows = pq.read_table(path, columns=["id", "text", "language"]).to_pylist()
    rows = [row for row in rows if row["language"] == "en"]
    random.Random(seed).shuffle(rows)
    return [Document(text=row["text"], id=row["id"]) for row in rows[:count]]


def filters():
    return {
        "gopher_rep": GopherRepetitionFilter(),
        "gopher_qual": GopherQualityFilter(),
        "c4": C4QualityFilter(filter_no_terminal_punct=False),
        "fineweb": FineWebQualityFilter(),
    }


def run(order, docs, steps):
    """The kept documents, and per filter: pages seen, pages dropped, seconds."""
    seen = dict.fromkeys(order, 0)
    dropped = dict.fromkeys(order, 0)
    seconds = dict.fromkeys(order, 0.0)
    kept = []
    for doc in docs:
        for name in order:
            seen[name] += 1
            start = perf_counter()
            passed, _ = get_filter_result(steps[name].filter(doc))
            seconds[name] += perf_counter() - start
            if not passed:
                dropped[name] += 1
                break
        else:
            kept.append(doc)
    return kept, seen, dropped, seconds


def compare(path):
    """Measure both orders, and save how long they take and which pages they keep."""
    usual = None
    for name, order in ORDERS.items():
        command = [sys.executable, __file__, path, order, str(PAGES)]
        runs = [
            json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
            for _ in range(REPEATS)
        ]
        first = runs[0]
        assert len({run["kept_sha256"] for run in runs}) == 1
        kept = set(first["kept_ids"])
        usual = usual or kept
        measured = {
            "ms_per_page": [run["ms_per_page"] for run in runs],
            "kept": len(kept),
            "lost": len(usual - kept),
            "added": len(kept - usual),
            "rejected": {n: first["dropped"][n] / (first["seen"][n] or 1) for n in first["order"]},
        }
        print(name, measured)
        save("extracted_pages", name, order=first["order"], pages=first["pages"], **measured)


def main():
    if len(sys.argv) == 2:
        compare(sys.argv[1])
        return
    path, order, count = sys.argv[1], sys.argv[2].split(","), int(sys.argv[3])
    docs = english_pages(path, count)
    run(order, [copy.deepcopy(doc) for doc in docs[:200]], filters())  # load the tokenizers
    start = perf_counter()
    kept, seen, dropped, seconds = run(order, docs, filters())
    total = perf_counter() - start
    digest = hashlib.sha256()
    for doc in kept:
        digest.update(f"{doc.id}\0{doc.text}\1".encode())
    print(
        json.dumps(
            {
                "order": order,
                "pages": len(docs),
                "ms_per_page": total / len(docs) * 1000,
                "filter_ms_per_page": {name: s / len(docs) * 1000 for name, s in seconds.items()},
                "seen": seen,
                "dropped": dropped,
                "kept": len(kept),
                "kept_ids": sorted(doc.id for doc in kept),
                "kept_sha256": digest.hexdigest(),
            }
        )
    )


if __name__ == "__main__":
    main()
