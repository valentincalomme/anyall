"""What the iterable costs per input, compared with a plain expression.

uv run benchmarks/overhead.py
"""

from timeit import repeat

from results import save

from anyall import checks


def one(x):
    return x > 0


def two(x):
    return x < 100


def three(x):
    return x != 50


small_checks = checks(one, two, three)
VERSIONS = {
    "one(x) and two(x) and three(x)": lambda: one(7) and two(7) and three(7),
    "all(check(x) for check in ...)": lambda: all(check(7) for check in (one, two, three)),
    "all(small_checks(x))": lambda: all(small_checks(7)),
}
spent = {name: min(repeat(v, number=100_000, repeat=5)) * 10 for name, v in VERSIONS.items()}
for name, microseconds in spent.items():
    print(f"{name:32} {microseconds:.2f} µs")
plain, _, iterable = spent.values()
save("overhead", "three checks", plain_us=plain, checks_us=iterable)
