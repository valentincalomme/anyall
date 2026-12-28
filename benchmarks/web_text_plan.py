"""Does branching beat one good order on the FineWeb filters?

Uses the filters and pages of web_text.py. Every fresh page goes through each
version, with the filters' shared word cache emptied in between, so that no
version profits from another.

    uv run --group bench benchmarks/web_text_plan.py path/to/pages.json.gz [filter to leave out]
"""

import json
import sys
from time import perf_counter

from datatrove.utils.text import split_into_parts
from web_text import FILTERS, group_of, read

from predicate_profiler import plan

SAMPLES, FRESH = 1600, 1600
PROPERTIES = {"length": len, "lines": lambda text: text.count("\n")}


def main():
    path, *left_out = sys.argv[1:]
    pages = read(path, SAMPLES + FRESH)
    group = group_of([name for name in FILTERS if name not in left_out])
    for page in pages[-200:]:
        all(group(page))
    order = plan(all, group, pages[:SAMPLES], min_gain=0)
    tree = plan(all, group, pages[:SAMPLES], split_by=PROPERTIES, min_gain=0)
    versions = {"written order": group, "best order": order, "tree": tree}
    spent = dict.fromkeys(versions, 0.0)
    for page in pages[SAMPLES:]:
        answers = set()
        for name, version in versions.items():
            split_into_parts.cache_clear()
            start = perf_counter()
            answers.add(all(version(page)))
            spent[name] += perf_counter() - start
        assert len(answers) == 1
    print(order, tree, sep="\n\n", file=sys.stderr)
    measured = {name: seconds / FRESH * 1000 for name, seconds in spent.items()}
    expected = {
        "written order": tree.current.seconds * 1000,
        "best order": order.expected.seconds * 1000,
        "tree": tree.expected.seconds * 1000,
    }
    print(json.dumps({"expected_ms": expected, "measured_ms": measured}, indent=2))


if __name__ == "__main__":
    main()
