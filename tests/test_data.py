"""Results can be stored and passed on as data, without the inputs."""

import asyncio
import json
import time
from typing import Any

import pytest

from anyall import (
    aio,
    check,
    checks,
    compare,
    plan,
    profile,
    some,
    tune,
)
from anyall._data import plain

SECRET = "ada@example.com"


@check(cost=1)
def known(user: dict[str, Any]) -> bool:
    """Raise an error that repeats personal data, as real checks do."""
    if user["n"] % 50 == 0:
        msg = f"cannot read {user['email']}"
        raise ValueError(msg)
    return bool(user["n"] % 3)


@check(cost=5)
def active(user: dict[str, Any]) -> bool:
    """Take some time, and cost the most."""
    time.sleep(0.1)
    return bool(user["n"] % 2)


def short(user: dict[str, Any]) -> bool:
    """Settle only a few inputs."""
    return bool(user["n"] < 150)


def region(user: dict[str, Any]) -> tuple[str, ...]:
    """A property with a value that JSON doesn't have."""
    return ("eu",) if user["n"] % 2 else ("us",)


async def waits(user: dict[str, Any]) -> bool:
    """Stand in for a check that calls a service."""
    return bool(user["n"] % 5)


USERS = [{"n": n, "email": SECRET} for n in range(200)]
user_checks = checks(active, known, short, name="user_checks")


def tuned(minimise: Any) -> Any:
    """What self-tuning knows after it explored a few inputs."""
    tuning = tune(all, user_checks, minimise=minimise)
    tuning._rate = 1.0
    for user in USERS[1:9]:
        all(tuning(user))
    return tuning.info()


RESULTS: dict[str, Any] = {
    "explanation": lambda: user_checks(USERS[50]).explain(),
    "profile": lambda: profile(all, user_checks, USERS),
    "comparison": lambda: compare(any, checks(short), checks(active), USERS),
    "plan": lambda: plan(all, checks(active, some(short, known)), USERS, split={"region": region}),
    "aio.plan": lambda: asyncio.run(
        aio.plan(all, aio.checks(aio.together(waits, active), short), USERS[:20])
    ),
    "tuning": lambda: tuned("time"),
}


class TestEveryResult:
    """What holds for each kind of result."""

    @pytest.mark.parametrize("kind", RESULTS)
    def test_survives_json_and_leaves_out_the_inputs(self, kind: str) -> None:
        """Inputs can hold personal data, which should not end up in a log."""
        result = RESULTS[kind]()
        data = result.dict()
        assert data["kind"] == kind
        assert json.loads(result.json()) == data
        assert SECRET not in result.json(indent=2)
        assert str(result)


class TestExplanation:
    """The data of an explanation follows the checks."""

    def test_nests_what_is_nested(self) -> None:
        """A group has its own result, and those of its checks below it."""
        nested = checks(some(active, short, name="usable"))({"n": 151, "email": ""}).explain()
        [usable] = nested.dict()["checks"]
        assert usable["status"] == "passed"
        assert [(c["name"], c["status"]) for c in usable["checks"]] == [
            ("active", "passed"),
            ("short", "failed"),
        ]

    def test_gives_the_message_of_an_error_only_when_asked(self) -> None:
        """A message often repeats a part of the input."""
        explained = user_checks({"n": 50, "email": SECRET}).explain()
        [_, broken, _] = explained.dict()["checks"]
        assert broken == {"name": "known", "status": "error", "error": "ValueError", "checks": []}
        [_, broken, _] = json.loads(explained.json(messages=True))["checks"]
        assert broken["message"] == f"cannot read {SECRET}"


class TestProfile:
    """The numbers of a profile fit together."""

    def test_outcomes_add_up_to_the_checks(self) -> None:
        """Each input is counted once in the outcomes, and once for each check."""
        data = profile(all, user_checks, USERS).dict()
        assert sum(o["inputs"] for o in data["outcomes"]) == data["samples"] == 200
        for i, stats in enumerate(data["checks"]):
            passed = sum(o["inputs"] for o in data["outcomes"] if o["results"][i] == "passed")
            seconds = sum(o["seconds"][i] for o in data["outcomes"])
            assert stats["passed"] == passed
            assert stats["seconds"] == pytest.approx(seconds)
            assert stats["runs"] == stats["passed"] + stats["failed"] + stats["raised"]

    def test_has_no_rank_for_a_check_that_never_settles_anything(self) -> None:
        """Infinity is not a number in JSON, so there is none."""
        [only] = profile(all, checks(lambda x: True), [1, 2]).dict()["checks"]
        assert only["rank"] is None

    def test_passed_means_the_same_for_all_and_any(self) -> None:
        """For `any`, a check that passes is the one that settles it. It still passed."""
        [only] = profile(any, checks(active), USERS).dict()["checks"]
        assert (only["passed"], only["failed"]) == (100, 100)


class TestPlan:
    """The data of a plan can be followed step by step."""

    def test_shows_splits_and_checks(self) -> None:
        """Each region has a check that only fails there, so the plan splits on the region."""

        def slow_if(wanted: tuple[str, ...]) -> Any:
            def run(user: dict[str, Any]) -> bool:
                return user["n"] % 10 > 6 if region(user) == wanted else True

            return check(cost=1)(run)

        eu, us = slow_if(("eu",)), slow_if(("us",))
        data = plan(
            all, checks(eu, us), USERS * 2, split={"region": region}, minimise="cost"
        ).dict()
        split = data["steps"]
        assert (split["step"], split["property"], split["operator"]) == ("split", "region", "==")
        assert split["value"] in {"('eu',)", "('us',)"}
        assert {split["yes"]["position"], split["no"]["position"]} == {0, 1}
        assert split["yes"]["passed"]["passed"] == {"step": "answer", "answer": True}


class TestTuning:
    """The data of self-tuning has the units apart."""

    def test_keeps_time_and_cost_apart(self) -> None:
        """A cost in dollars and a time in seconds must never be added up."""
        data = tuned("cost").dict()
        assert data["before"]["cost"] >= 5, "the cost of `active` is missing"
        assert data["before"]["seconds"] == pytest.approx(0.1)
        assert data["checks"][0]["mean"] == pytest.approx(0.1)


class TestValues:
    """The value of a property can be anything, and JSON takes only a few types."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            pytest.param(3, 3, id="a whole number"),
            pytest.param(2.5, 2.5, id="a number"),
            pytest.param(True, True, id="a boolean"),
            pytest.param(None, None, id="nothing"),
            pytest.param("eu", "eu", id="text"),
            pytest.param(float("inf"), "inf", id="infinity, which JSON doesn't have"),
            pytest.param(("eu", 1), "('eu', 1)", id="anything else"),
        ],
    )
    def test_become_plain(self, value: Any, expected: Any) -> None:
        """Numbers, text and booleans stay what they are, and the rest becomes text."""
        assert plain(value) == expected
        assert type(plain(value)) is type(expected)
