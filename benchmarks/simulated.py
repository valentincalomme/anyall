"""Do predicted savings match measured ones? Simulated checks that sleep.

Each scenario is profiled on one set of inputs. The current and suggested
orders are then both timed, called as in production, on fresh inputs.

    uv run benchmarks/simulated.py [scenario ...]
"""

import json
import random
import sys
from time import sleep

from predicate_profiler import check, checks, compare, profile

PROFILED, FRESH = 1500, 6000


def fake_check(name, milliseconds, after=()):
    def run(item):
        sleep(milliseconds / 1000)
        return item[name]

    run.__name__ = name
    return check(after=after)(run)


def order_checks():
    schema = fake_check("schema_ok", 0.01)
    return (
        schema,
        fake_check("customer_exists", 0.5, after=schema),
        fake_check("address_valid", 4.0, after=schema),
        fake_check("in_stock", 0.8, after=schema),
    )


def independent(**fail_rates):
    return lambda rng: {name: rng.random() >= rate for name, rate in fail_rates.items()}


def overlapping(rng):
    """Out-of-stock orders mostly also have an unknown customer."""
    bad = rng.random() < 0.3
    return {
        "schema_ok": rng.random() >= 0.05,
        "customer_exists": not (bad and rng.random() < 0.95),
        "in_stock": not (bad and rng.random() < 0.9),
        "address_valid": rng.random() >= 0.15,
    }


def access_checks():
    return (
        fake_check("shared_with_team", 3.0),
        fake_check("is_public", 0.4),
        fake_check("is_owner", 0.2),
    )


SCENARIOS = {
    "many rejections": (
        all,
        checks(*order_checks()),
        independent(schema_ok=0.05, customer_exists=0.01, address_valid=0.02, in_stock=0.35),
    ),
    "overlapping failures": (all, checks(*order_checks()), overlapping),
    "few rejections": (
        all,
        checks(*order_checks()),
        independent(schema_ok=0.01, customer_exists=0.01, address_valid=0.01, in_stock=0.02),
    ),
    "any": (
        any,
        checks(*access_checks()),
        independent(shared_with_team=0.6, is_public=0.7, is_owner=0.5),
    ),
}


def main():
    results = []
    for name in sys.argv[1:] or SCENARIOS:
        decide, group, make = SCENARIOS[name]
        rng = random.Random(0)
        result = profile(decide, group, [make(rng) for _ in range(PROFILED)])
        fresh = [make(rng) for _ in range(FRESH)]
        assert [decide(group(x)) for x in fresh[:200]] == [
            decide(result.best(x)) for x in fresh[:200]
        ]
        timed = compare(decide, group, result.best, fresh)
        print(f"--- {name}\n{result}\n", file=sys.stderr)
        results.append(
            {
                "scenario": name,
                "suggested": repr(result.best),
                "predicted_saving": result.saving,
                "measured_saving": timed.saving,
                "predicted_current_ms": result.current_seconds * 1000,
                "predicted_best_ms": result.best_seconds * 1000,
                "current_ms": timed.current_seconds * 1000,
                "best_ms": timed.other_seconds * 1000,
            }
        )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
