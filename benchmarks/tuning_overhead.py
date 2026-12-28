"""What self-tuning costs: per usual input, per explored input and per search.

uv run benchmarks/tuning_overhead.py
"""

import random
from time import perf_counter
from timeit import repeat

from predicate_profiler import checks, self_tuning


def one(x):
    return x > 0


def two(x):
    return x < 100


def three(x):
    return x != 50


def per_call(version, number=20_000):
    return min(repeat(version, number=number, repeat=7)) / number * 1e6


fixed = checks(one, two, three)
usual = self_tuning(all, fixed, explore=0)
explored = self_tuning(all, fixed, explore=1)
explored._rate, explored._limit_exploring = 1.0, lambda: None  # explore every input
print(f"fixed order      {per_call(lambda: all(fixed(7))):6.1f} µs per input")
print(f"usual input      {per_call(lambda: all(usual(7))):6.1f} µs")
print(f"explored input   {per_call(lambda: all(explored(7)), 2_000):6.1f} µs, searches included")

for count in (3, 5, 7, 10, 14):
    rng = random.Random(0)
    many = checks(*[lambda x, i=i: x[i] for i in range(count)])
    tuned = self_tuning(all, many, explore=0)
    tuned._rate = 1.0
    for _ in range(200):
        all(tuned([rng.random() < 0.7 for _ in range(count)]))
    start = perf_counter()
    for _ in range(5):
        tuned._choose_order()
    print(f"search with {count:2} checks  {(perf_counter() - start) / 5 * 1000:6.1f} ms")
