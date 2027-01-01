"""Does self-tuning follow a database that grows and then gets an index?

New accounts are checked against a SQLite table and a list of blocked words.
The table starts small, grows, and is then indexed. Each input goes through
every version, in turn, so all versions see the same inputs and conditions.

    uv run benchmarks/drift.py [inputs per phase]
"""

import random
import re
import sqlite3
import sys
from time import perf_counter

from results import save

from anyall import checks, profile, tune

SAMPLES = 500
rng = random.Random(0)
blocked = re.compile("|".join(f"{rng.randrange(10**8):08x}" for _ in range(60)))
database = sqlite3.connect(":memory:")
database.execute("create table accounts (email text)")
rows = 0


def email_is_new(account):
    found = database.execute(
        "select 1 from accounts where email = ? limit 1", (account["email"],)
    ).fetchone()
    return found is None


def bio_is_clean(account):
    return blocked.search(account["bio"]) is None


def grow(to):
    global rows
    new = [(f"user{n}@example.com",) for n in range(rows, to)]
    database.executemany("insert into accounts values (?)", new)
    rows = to


def account():
    known = rng.random() < 0.3
    words = [f"{rng.randrange(10**8):08x}" for _ in range(40)]
    if rng.random() < 0.3:
        words[-1] = rng.choice(blocked.pattern.split("|"))
    number = rng.randrange(rows) if known else rows + rng.randrange(10**6)
    return {"email": f"user{number}@example.com", "bio": " ".join(words)}


def main():
    inputs = int(sys.argv[1]) if len(sys.argv) > 1 else 20_000
    account_checks = checks(bio_is_clean, email_is_new)
    grow(200)
    once = profile(all, account_checks, [account() for _ in range(SAMPLES)])
    versions = {
        "fixed order": once.best,
        "self-tuning": tune(all, once.best),
        "always the best order": None,
    }
    phases = {
        "200 accounts": lambda: None,
        "20,000 accounts": lambda: grow(20_000),
        "with an index": lambda: database.execute("create index by_email on accounts (email)"),
    }
    for phase, change in phases.items():
        change()
        best = profile(all, account_checks, [account() for _ in range(SAMPLES)])
        versions["always the best order"] = best.best
        names = list(versions)
        seconds = dict.fromkeys(names, 0.0)
        settled = None
        start_changes = versions["self-tuning"].info().changes
        for n in range(inputs):
            item = account()
            rng.shuffle(names)
            for name in names:
                start = perf_counter()
                all(versions[name](item))
                seconds[name] += perf_counter() - start
            if n % 100 == 0 and versions["self-tuning"].info().changes != start_changes:
                settled = n if settled is None else settled
        print(f"--- {phase}: best is {best.best!r}")
        for name, spent in seconds.items():
            print(f"{name:22} {spent / inputs * 1e6:7.1f} µs per input")
        print(f"order first changed after about {settled} inputs")
        print(versions["self-tuning"].info(), end="\n\n")
        per_input = {name: spent / inputs * 1e6 for name, spent in seconds.items()}
        save(
            "drift",
            phase,
            inputs=inputs,
            fixed_us=per_input["fixed order"],
            self_tuning_us=per_input["self-tuning"],
            best_us=per_input["always the best order"],
            changed_after=settled,
        )


if __name__ == "__main__":
    main()
