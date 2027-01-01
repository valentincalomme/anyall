"""When does splitting on a property beat one good order? Simulated.

Two checks, and two kinds of input that are equally common. Per case, run times
or failure rates differ between the kinds, or not. The table shows what a plan
that may ask for the kind saves on fresh inputs, on top of the best single order.

    uv run benchmarks/when_to_split.py
"""

import operator
import random
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter, sleep

from results import save

from anyall import checks, plan

SAMPLES, FRESH = 1000, 2000

# For kinds 0 and 1: milliseconds and failure rate of check a, then of check b.
CASES = {
    "nothing differs": [((1.0, 0.3), (1.2, 0.3))] * 2,
    "run times differ, the best order does not": [
        ((0.3, 0.3), (2.0, 0.3)),
        ((1.5, 0.3), (2.0, 0.3)),
    ],
    "run times change the best order, 30% fail": [
        ((0.3, 0.3), (1.2, 0.3)),
        ((4.0, 0.3), (1.2, 0.3)),
    ],
    "run times change the best order, 70% fail": [
        ((0.3, 0.7), (1.2, 0.7)),
        ((4.0, 0.7), (1.2, 0.7)),
    ],
    "results change the best order": [
        ((1.0, 0.6), (1.2, 0.1)),
        ((1.0, 0.1), (1.2, 0.6)),
    ],
    "both change the best order": [
        ((0.3, 0.6), (1.2, 0.1)),
        ((4.0, 0.1), (1.2, 0.6)),
    ],
}


def run_check(position):
    def run(item):
        milliseconds, passes = item["checks"][position]
        sleep(milliseconds / 1000)
        return passes

    run.__name__ = "ab"[position]
    return run


def make(case, rng):
    kind = rng.randrange(2)
    return {"kind": kind, "checks": [(ms, rng.random() >= rate) for ms, rate in case[kind]]}


def measure(name):
    rng = random.Random(0)
    parts = checks(run_check(0), run_check(1), name="both")
    samples = [make(CASES[name], rng) for _ in range(SAMPLES)]
    fresh = [make(CASES[name], rng) for _ in range(FRESH)]
    order = plan(all, parts, samples, gain=0)
    tree = plan(all, parts, samples, split={"kind": operator.itemgetter("kind")})
    spent = []
    for version in (order, tree):
        start = perf_counter()
        for item in fresh:
            all(version(item))
        spent.append((perf_counter() - start) / FRESH * 1000)
    return name, "kind" in tree.source, *spent


def main():
    with ProcessPoolExecutor() as pool:
        for name, splits, order, tree in pool.map(measure, CASES):
            saving = 1 - tree / order
            print(f"{name:46} splits: {splits!s:5}  {order:.2f} to {tree:.2f} ms  {saving:.0%}")
            save("when_to_split", name, splits=splits, best_order_ms=order, plan_ms=tree)


if __name__ == "__main__":
    main()
