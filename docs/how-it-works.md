# How it works

1. **Record.** Every check runs on every sample input. Its result, its duration and any error are kept. The run order varies per input, so that work shared between checks is not always charged to the same one.
2. **Replay.** For a given order, the recordings show where each input would have stopped and how long that would have taken. Nothing has to run again.
3. **Search.** With up to 14 checks, the search covers every order that `after` allows and finds the fastest for the sample. With more checks it picks the check with the least time per settled input, then repeats that for the inputs that are left. That is usually good, but not always the best.

## Why not sort by time and failure rate?

For independent checks, sorting by time divided by failure rate gives the best order. That is the `time/fails` column in the report. Real checks are often not independent: if two checks reject the same inputs, the second adds almost nothing after the first. The replay uses the recorded results per input, so it takes this into account.

## Covering every order without trying each one

Fourteen checks have 87 billion orders. What a check adds to the total time depends on which checks ran before it, not on their order. So the search only has to look at each set of checks once, which leaves 16,384 sets. Inputs with the same results are merged first.

## Errors

A check that raises an error stops the whole group, as it does in production. The profiler never suggests an order that raises an error on a sample input where the current order does not.

## Background

Databases have used this idea for a long time:

- [Adaptive ordering of pipelined stream filters](https://cs.emory.edu/~cheung/Courses/584/Syllabus/papers/2004-Babu-Ordering-Stream-filters.pdf) (2004) introduced A-Greedy, which the search for more than 14 checks resembles.
- [ClickHouse](https://github.com/ClickHouse/ClickHouse/pull/122508) has a pull request that reorders the arguments of `and` and `or`.
- [Adaptive filter ordering in Spark](https://arxiv.org/pdf/1905.01349) does this while a query runs.
