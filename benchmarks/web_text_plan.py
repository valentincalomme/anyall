"""Does branching beat one good order on the FineWeb filters?

Uses the filters and pages of web_text.py. Every fresh page goes through each
version, with the filters' shared word cache emptied in between, so that no
version profits from another.

    uv run --group bench benchmarks/web_text_plan.py path/to/pages.json.gz [filter to leave out]
"""

import sys
from time import perf_counter

from datatrove.utils.text import split_into_parts
from results import save
from web_text import FILTERS, group_of, read

from anyall import plan

SAMPLES, FRESH = 1600, 1600
PROPERTIES = {"length": len, "lines": lambda text: text.count("\n")}


def main():
    path, *left_out = sys.argv[1:]
    pages = read(path, SAMPLES + FRESH)
    group = group_of([name for name in FILTERS if name not in left_out])
    for page in pages[-200:]:
        all(group(page))
    order = plan(all, group, pages[:SAMPLES], gain=0)
    tree = plan(all, group, pages[:SAMPLES], split=PROPERTIES, gain=0)
    versions = {"written order": group, "best order": order, "plan": tree}
    spent = dict.fromkeys(versions, 0.0)
    for page in pages[SAMPLES:]:
        answers = set()
        for name, version in versions.items():
            split_into_parts.cache_clear()
            start = perf_counter()
            answers.add(all(version(page)))
            spent[name] += perf_counter() - start
        assert len(answers) == 1
    print(order, tree, sep="\n\n", end="\n\n")
    measured = {name: seconds / FRESH * 1000 for name, seconds in spent.items()}
    print(measured)
    save(
        "web_text_plan",
        f"without {', '.join(sorted(left_out))}" if left_out else "all four",
        planned=SAMPLES,
        timed=FRESH,
        expected_written_ms=tree.before.seconds * 1000,
        expected_best_ms=order.after.seconds * 1000,
        expected_plan_ms=tree.after.seconds * 1000,
        written_ms=measured["written order"],
        best_ms=measured["best order"],
        plan_ms=measured["plan"],
    )


if __name__ == "__main__":
    main()
