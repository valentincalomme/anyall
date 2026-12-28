import asyncio
import json
from typing import Any

import pytest

from predicate_profiler import (
    any_of,
    async_checks,
    async_plan,
    check,
    checks,
    compare,
    plan,
    profile,
    self_tuning,
    together,
)
from predicate_profiler._data import plain

SECRET = "ada@example.com"


@check(cost=1)
def known(user: dict[str, Any]) -> bool:
    if user["n"] % 50 == 0:
        raise ValueError(f"cannot read {user['email']}")
    return bool(user["n"] % 3)


@check(cost=5)
def active(user: dict[str, Any]) -> bool:
    return bool(user["n"] % 2)


def short(user: dict[str, Any]) -> bool:
    return bool(user["n"] < 150)


def region(user: dict[str, Any]) -> tuple[str, ...]:
    return ("eu",) if user["n"] % 2 else ("us",)


async def waits(user: dict[str, Any]) -> bool:
    return bool(user["n"] % 5)


USERS = [{"n": n, "email": SECRET} for n in range(200)]
user_checks = checks(active, known, short, name="user_checks")


def tuned(minimise: Any) -> Any:
    tuning = self_tuning(all, user_checks, minimise=minimise)
    tuning._rate = 1.0
    for user in USERS[1:9]:
        all(tuning(user))
    return tuning.info()


RESULTS: dict[str, Any] = {
    "explanation": lambda: user_checks(USERS[50]).explain(),
    "profile": lambda: profile(all, user_checks, USERS),
    "comparison": lambda: compare(any, checks(short), checks(active), USERS),
    "plan": lambda: plan(
        all, checks(active, any_of(short, known)), USERS, split_by={"region": region}
    ),
    "async_plan": lambda: asyncio.run(
        async_plan(all, async_checks(together(waits, active), short), USERS[:20])
    ),
    "tuning": lambda: tuned("time"),
}


@pytest.mark.parametrize("kind", RESULTS)
def test_every_result_survives_json_and_leaves_out_the_inputs(kind: str) -> None:
    result = RESULTS[kind]()
    data = result.to_dict()
    assert data["kind"] == kind
    assert json.loads(result.to_json()) == data
    assert SECRET not in result.to_json(indent=2)
    assert str(result)


def test_an_explanation_gives_the_message_of_an_error_only_when_asked() -> None:
    explained = user_checks({"n": 50, "email": SECRET}).explain()
    [_, broken, _] = explained.to_dict()["checks"]
    assert broken == {"name": "known", "status": "error", "error": "ValueError", "checks": []}
    [_, broken, _] = json.loads(explained.to_json(error_messages=True))["checks"]
    assert broken["error_message"] == f"cannot read {SECRET}"


def test_nested_checks_are_nested_in_the_data() -> None:
    nested = checks(any_of(active, short, name="usable"))({"n": 151, "email": ""}).explain()
    [usable] = nested.to_dict()["checks"]
    assert usable["status"] == "passed"
    assert [(c["name"], c["status"]) for c in usable["checks"]] == [
        ("active", "passed"),
        ("short", "failed"),
    ]


def test_the_outcomes_of_a_profile_add_up_to_its_checks() -> None:
    data = profile(all, user_checks, USERS).to_dict()
    assert sum(o["inputs"] for o in data["outcomes"]) == data["samples"] == 200
    for i, stats in enumerate(data["checks"]):
        passed = sum(o["inputs"] for o in data["outcomes"] if o["results"][i] == "passed")
        seconds = sum(o["seconds"][i] for o in data["outcomes"])
        assert stats["passed"] == passed
        assert stats["total_seconds"] == pytest.approx(seconds)
        assert stats["runs"] == stats["passed"] + stats["failed"] + stats["errors"]


def test_a_check_that_never_settles_anything_has_no_time_per_settled_input() -> None:
    [only] = profile(all, checks(lambda x: True), [1, 2]).to_dict()["checks"]
    assert only["seconds_per_settled_input"] is None


def test_passed_means_the_same_for_any() -> None:
    [only] = profile(any, checks(active), USERS).to_dict()["checks"]
    assert (only["passed"], only["failed"]) == (100, 100)


def test_the_steps_of_a_plan_show_splits_and_checks() -> None:
    def slow_if(wanted: tuple[str, ...]) -> Any:
        def run(user: dict[str, Any]) -> bool:
            return user["n"] % 10 > 6 if region(user) == wanted else True

        return check(cost=1)(run)

    eu, us = slow_if(("eu",)), slow_if(("us",))
    data = plan(
        all, checks(eu, us), USERS * 2, split_by={"region": region}, minimise="cost"
    ).to_dict()
    split = data["steps"]
    assert (split["step"], split["property"], split["operator"]) == ("split", "region", "==")
    assert split["value"] in ("('eu',)", "('us',)")
    assert {split["yes"]["position"], split["no"]["position"]} == {0, 1}
    assert split["yes"]["passed"]["passed"] == {"step": "answer", "answer": True}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (3, 3),
        (2.5, 2.5),
        (True, True),
        (None, None),
        ("eu", "eu"),
        (float("inf"), "inf"),
        (("eu", 1), "('eu', 1)"),
    ],
)
def test_values_of_properties_become_plain(value: Any, expected: Any) -> None:
    assert plain(value) == expected
    assert type(plain(value)) is type(expected)


def test_tuning_keeps_time_and_cost_apart() -> None:
    data = tuned("cost").to_dict()
    assert data["written_cost"] >= 5
    assert 0 < data["written_seconds"] < 1
    assert data["checks"][0]["mean_seconds"] < 1
