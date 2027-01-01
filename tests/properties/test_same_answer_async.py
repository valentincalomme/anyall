"""Whatever async checks run together, the answer stays the same."""

import asyncio

from hypothesis import given
from hypothesis import strategies as st

from anyall import aio
from tests.properties.cases import Case, assert_right, async_answer, async_cases


@given(async_cases())
def test_together_and_planned(made: tuple[Case, aio.Checks]) -> None:
    """Checks that run together finish in any order, and some are cancelled."""
    case, written = made

    async def main() -> None:
        planned = await aio.plan(case.decide, written, case.samples, trials=2)
        for way in (written, *(option.checks for option in planned.options)):
            for item in case.items:
                results = way(item)
                before = await async_answer(case.decide, results)
                assert_right(case, before, item)
                await results.explain()
                after = await async_answer(case.decide, results)
                assert_right(case, after, item)
                if all(len(stage) == 1 for stage in way.stages):
                    assert after == before, item
                # If checks run together, whichever finishes first decides: an error or an answer.
                assert before in {"error", after}, item

    asyncio.run(main())
    assert case.too_early == [], "a check ran before what it relies on had passed"


@given(made=async_cases(), data=st.data(), rate=st.sampled_from([0.0, 1.0]))
def test_self_tuning_in_any_way(
    made: tuple[Case, aio.Checks], data: st.DataObject, rate: float
) -> None:
    """The way can be any that it may ever choose, and an explanation fits it too."""
    case, written = made
    tuned = aio.tune(case.decide, written)
    way: list[tuple[int, ...]] = []
    left = set(range(len(written.checks)))
    while left:
        ready = [
            i
            for i in left
            if not written.needs(written.checks[i]) & {written.checks[j] for j in left}
        ]
        stage = data.draw(st.lists(st.sampled_from(ready), min_size=1, unique=True))
        way.append(tuple(stage))
        left -= set(stage)

    async def main() -> None:
        for item in case.items:
            tuned.way, tuned._rate = tuple(way), rate
            results = tuned(item)
            before = await async_answer(case.decide, results)
            expected = await async_answer(case.decide, written(item))
            assert_right(case, before, item)
            if expected != "error":
                assert before is expected, item
            await results.explain()
            after = await async_answer(case.decide, results)
            assert_right(case, after, item)
            if all(len(stage) == 1 for stage in way):
                assert after == before, item
            # If checks run together, whichever finishes first decides: an error or an answer.
            assert before in {"error", after}, item

    asyncio.run(main())
    assert case.too_early == [], "a check ran before what it relies on had passed"
