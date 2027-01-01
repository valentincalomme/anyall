"""What branching can save on paid checks. Simulated: rates and prices are made up.

May a support reply be sent automatically? Two checks ask a language model, and
one queries a database. Long messages usually fail for another reason than short
ones. The plan minimises cost. Both versions then run on fresh inputs, counting
every call.

    uv run benchmarks/simulated_plan.py
"""

import operator
import random
from collections import Counter

from results import save

from anyall import check, checks, plan, profile, some

calls = Counter()


def fake_check(name, cost):
    def run(message):
        calls[name] += 1
        return message[name]

    run.__name__ = name
    return check(cost=cost)(run)


PRICES = {"is_polite": 0.2, "answers_question": 1.0, "is_customer": 0.01, "is_partner": 0.05}
reply_checks = checks(
    fake_check("answers_question", PRICES["answers_question"]),
    fake_check("is_polite", PRICES["is_polite"]),
    some(
        fake_check("is_partner", PRICES["is_partner"]),
        fake_check("is_customer", PRICES["is_customer"]),
        name="is_known",
    ),
    name="reply_checks",
)


def message(rng):
    length = rng.choice([80, 1500])
    long = length > 1000
    return {
        "length": length,
        "answers_question": rng.random() < (0.1 if long else 0.95),
        "is_polite": rng.random() < (0.97 if long else 0.4),
        "is_partner": rng.random() < 0.1,
        "is_customer": rng.random() < 0.9,
    }


def spend(version, messages):
    calls.clear()
    answers = [all(version(m)) for m in messages]
    used = {name: calls[name] / len(messages) for name in PRICES}
    return answers, sum(PRICES[n] * used[n] for n in PRICES), used


def main():
    rng = random.Random(0)
    samples = [message(rng) for _ in range(2000)]
    fresh = [message(rng) for _ in range(20_000)]
    order = plan(all, reply_checks, samples, minimise="cost")
    tree = plan(
        all, reply_checks, samples, split={"length": operator.itemgetter("length")}, minimise="cost"
    )
    print(profile(all, reply_checks, samples), tree, sep="\n\n")
    versions = {"written order": reply_checks, "without properties": order, "with length": tree}
    answers = {}
    for name, version in versions.items():
        answers[name], cost, used = spend(version, fresh)
        expected = version.after.cost if version is not reply_checks else tree.before.cost
        print(f"{name}: expected {expected:.3f}, measured {cost:.3f}, calls {used}")
        save(
            "simulated_plan",
            name,
            planned=len(samples),
            timed=len(fresh),
            expected_cost=expected,
            cost=cost,
        )
    assert len({tuple(a) for a in answers.values()}) == 1


if __name__ == "__main__":
    main()
