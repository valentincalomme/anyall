# How it works

`all` and `any` give the same answer in every order, as long as they get every result they ask for. That is why reordering is safe: only the time and cost change.

1. **Record.** Every check runs on every sample input. Its result, its duration and any error are kept. The run order varies per input, so that work shared between checks is not always charged to the same one.
2. **Replay.** For a given order, the recordings show where each input would have stopped and how long that would have taken. Nothing has to run again.
3. **Search.** With up to 14 checks, the search covers every order that `after` allows and finds the fastest for the sample. With more checks it picks the check with the least time per settled input, then repeats that for the inputs that are left. That is usually good, but not always the best.

## Why not sort by time and failure rate?

For independent checks, sorting by time divided by failure rate gives the best order. That is the `time/fails` column in the report. Real checks are often not independent: if two checks reject the same inputs, the second adds almost nothing after the first. The replay uses the recorded results per input, so it takes this into account.

## Covering every order without trying each one

Fourteen checks have 87 billion orders. What a check adds to the total time depends on which checks ran before it, not on their order. So the search only has to look at each set of checks once, which leaves 16,384 sets. Inputs with the same results are merged first.

## Plans

With `all` and no nested checks, a plan cannot beat the best order by looking at results alone. The next check only runs if everything so far has passed, so there is one path. A plan can do better in two cases:

- **Nested checks.** Inside `checks(a, any_of(b, c), d)`, the best next check depends on what `b` returned.
- **Properties.** Long inputs may be slower to check than short ones, or fail for another reason. If that changes the best order, each deserves its own.

The search looks at every state the plan can be in: which checks ran, what they returned, and what is known about the input. For each state it finds the cheapest next step, using only the samples that reach it. All statistics are therefore conditional on what is already known.

If an input gets to a point that no sample reached, the remaining checks run in the written order. So a new combination of results still gets the right answer.

## Errors

A check that raises an error stops `all` or `any`, as it does in production. The profiler never suggests an order that raises an error on a sample input where the current order does not.

## Background

Databases have used these ideas for a long time:

- [Adaptive ordering of pipelined stream filters](https://cs.emory.edu/~cheung/Courses/584/Syllabus/papers/2004-Babu-Ordering-Stream-filters.pdf) (2004) introduced A-Greedy, which the search for more than 14 checks resembles.
- [ClickHouse](https://github.com/ClickHouse/ClickHouse/pull/122508) has a pull request that reorders the arguments of `and` and `or`.
- [Adaptive filter ordering in Spark](https://arxiv.org/pdf/1905.01349) does this while a query runs.
- [Exploiting Correlated Attributes in Acquisitional Query Processing](https://sites.umiacs.umd.edu/node/13367) (2005) uses cheap attributes to decide how to run expensive predicates.
- [Sequential testing](https://arxiv.org/html/2511.15742v1) is the research name for finding the cheapest way to evaluate such a function.

## Related packages

[predylogic](https://pypi.org/project/predylogic/) also combines checks and can show which passed and which failed. It has a rule engine with a schema, configuration files and reloading, which this package does not have. It does not measure checks or change their order.
