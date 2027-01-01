# Results

These measurements answer two questions: does the predicted saving match the real one, and how large is it, if there is one? They were made on 28 December 2026, with Python 3.13 on a 4-core Linux machine.

## Simulated checks

These checks sleep for a fixed time and fail at a set rate. The order was suggested from 1,500 inputs. The current and suggested orders were then timed on 6,000 other inputs, 3,000 for each order.

| Scenario | Predicted time per input | Measured time per input | Predicted saving | Measured saving |
| --- | --- | --- | --- | --- |
| `all`, a cheap check that often fails comes last | 5.26 to 3.78 ms | 5.37 to 3.85 ms | 28% | 28% |
| `any`, the slowest check comes first | 3.49 to 1.58 ms | 3.53 to 1.53 ms | 55% | 56% |
| `all`, almost nothing fails | 5.52 to 5.44 ms | 5.57 to 5.52 ms | 1% | 1% |
| `all`, failures overlap | 3.93 ms, no change | 3.97 and 3.91 ms | 0% | 1% (same order twice, so this is noise) |

When almost every input passes, every check has to run, so no order helps.

## Real filters on real web pages

This case uses four published quality filters from [datatrove](https://github.com/huggingface/datatrove), in the order used by the [FineWeb pipeline](https://github.com/huggingface/datatrove/blob/main/examples/fineweb.py). They ran on raw English web pages from the [C4 dataset](https://huggingface.co/datasets/allenai/c4) (`en.noclean`). The order was suggested from 2,000 pages and timed on 2,500 others, three times per order, each time in a new process. The table shows the median.

| Filters | Current order | Suggested order | Predicted saving | Measured saving |
| --- | --- | --- | --- | --- |
| All four | 14.7 ms per page | 3.2 ms per page | 84% | 78% |
| Without the FineWeb filter | 13.9 to 14.0 ms per page | no change | 0% | none, the order is the same |

Both orders kept the same 142 pages. Here every filter got the original text, so none could affect another. Almost all of the gain comes from moving one filter: the FineWeb filter is by far the cheapest, rejects 92% of these pages and came last.

!!! warning "This is not a speed-up of the FineWeb pipeline"
    The real pipeline first removes page menus and other clutter, and its C4 filter edits the text that the next filter sees. The next test shows what that changes.

### The same filters as the real pipeline runs them

This test used 5,000 English pages from [a public dataset](https://huggingface.co/datasets/kuluruvineeth/common-crawl-20-warcs-en-te) from which clutter was already removed. The filters ran one after the other on the same text, so the edits of the C4 filter reached the filters after it. The table shows the median of three runs.

| Order | Time per page | Pages kept |
| --- | --- | --- |
| As in the FineWeb pipeline | 15.9 ms | 2,135 |
| FineWeb filter first, C4 filter last | 10.5 ms, 34% less | 2,067 |

The faster order is not the same filter. It dropped 72 pages that the pipeline keeps and kept 4 others, together 3.6% of the kept pages. All 24 orders were tried on 1,000 pages. The only one that kept exactly the same pages was not faster.

The gain was also smaller to begin with. The FineWeb filter rejected 9% of the pages that reached it, against 92% of the raw pages above. So for this pipeline, the order is best left as it is.

## Plans compared with one good order

**Real filters: no extra gain.** The plan could split on the length and the number of lines of a page. It was made from 1,600 pages and timed on 1,600 others.

| Filters | Written order | Best order | Plan with properties |
| --- | --- | --- | --- |
| All four | 14.5 ms | 3.0 ms | 3.0 ms, the same order |
| Without the FineWeb filter | 14.2 ms | 14.0 ms, the written order | 14.0 ms |

In the second row the plan expected 3% less time by splitting on both properties. The measured difference is 1%, the same as between two runs of the written order. This is why a plan with properties has to be at least 5% better before it is chosen. The benchmark turns that rule off to show what happens without it.

**Simulated paid checks: a further 9%.** This made-up case was built to suit plans: long and short messages fail for different reasons, and two of the four checks are expensive. The plan was made from 2,000 messages, and every call was counted on 20,000 others. Costs are in made-up units.

| Version | Expected cost per message | Measured cost per message | Measured saving |
| --- | --- | --- | --- |
| Written order | 1.119 | 1.120 | |
| Plan without properties | 0.818 | 0.825 | 26% |
| Plan with length | 0.742 | 0.753 | 33% |

Finding a good order brings most of the gain.

## When a split on a property pays off

A split helps only if the property predicts a different best order. If run times and results are about the same for all inputs, there is nothing to gain. Different run times alone are not enough either: the order has to change, and enough inputs have to fail for the order to matter.

This was tested with two simulated checks and two equally common kinds of input. Each plan was made from 1,000 inputs and timed on 2,000 others.

| What differs between the kinds | Did the plan split? | Best single order | Plan | Extra saving |
| --- | --- | --- | --- | --- |
| Nothing | no | 1.97 ms | 1.97 ms | none |
| Run times, but the best order stays the same | no | 2.42 ms | 2.43 ms | none |
| Run times, and the best order changes; each check fails 30% | no | 2.89 ms | 2.89 ms | none |
| Run times, and the best order changes; each check fails 70% | yes | 1.96 ms | 1.64 ms | 16% |
| Results, and the best order changes | yes | 1.92 ms | 1.66 ms | 14% |
| Both, and the best order changes | yes | 2.28 ms | 1.92 ms | 16% |

## Fan out or wait

Four queries check made-up orders in a PostgreSQL 16 database with 3.5 million rows, on the same machine as the client. For the remote case, 5 ms was added to every query. Plans were made from 1,000 orders. Each version was then timed on 2,000 other orders.

| Queries | Orders at a time | Written order | All together | What the plan chose | Saving |
| --- | --- | --- | --- | --- | --- |
| 5 ms away | 1 | 21.1 ms | 8.5 ms | 8.4 ms, all together | 60% |
| 5 ms away | 16 | 26.3 ms | 19.5 ms | 18.6 ms, two one by one, then two together | 29% |
| Same machine | 1 | 2.4 ms | 2.8 ms | 2.3 ms, the written order | none |
| Same machine | 16 | 10.0 ms | 16.9 ms | 9.2 ms, one by one in another order | 8% |

Going by checks that were timed one at a time, running everything together should have been the fastest in all four rows. On the same machine it was 16% and 60% slower than the written order. There is almost nothing to wait for there, and every extra or cancelled query is work for the same processor. That is why `aio.plan` runs its best options for real before it suggests one.

## Self-tuning

New accounts are checked against a SQLite table and a list of 60 blocked words. The table starts with 200 accounts, grows to 20,000, and then gets an index. Each phase has 20,000 inputs, and every version saw the same ones. Times are per input.

| Phase | Fixed order | Self-tuning | Always the best order |
| --- | --- | --- | --- |
| 200 accounts | 15.3 µs | 17.6 µs | 15.3 µs |
| 20,000 accounts | 381 µs | 283 µs | 273 µs |
| 20,000 accounts, with an index | 11.5 µs | 14.2 µs | 11.5 µs |

The fixed order was the best one for the first phase. With the large table, self-tuning was 26% faster than that and 4% slower than the best order. When the fixed order was already right, self-tuning was 15% and 23% slower, because the checks themselves take so little time. It changed the order after about 400 inputs in the second phase and 5,000 in the third.

With three trivial checks, a usual input takes 5.1 µs instead of 3.8 µs, and an explored one 12.9 µs. A search for a better order takes 1.2 ms with seven checks, and 0.3 ms with fourteen, where a heuristic takes over.

### Async checks

The four queries from [Fan out or wait](#fan-out-or-wait), on a database that changes. One set of self-tuning checks, with `parallel=4`, kept what it learned from phase to phase. In each phase it got the number of orders in the second column. The other versions then ran on the second half of those. Times are per order, from one run.

| Phase | Orders | Written order | Plan made for this phase | Self-tuning, first half | Self-tuning, second half |
| --- | --- | --- | --- | --- | --- |
| 5 ms away, one at a time | 2,000 | 21.6 ms | 8.5 ms | 21.7 ms | 12.1 ms |
| 5 ms away, 16 at a time | 8,000 | 26.0 ms | 19.3 ms | 21.6 ms | 21.6 ms |
| Same machine, 16 at a time | 8,000 | 12.8 ms | 10.9 ms | 17.8 ms | 13.0 ms |
| Same machine, one at a time | 4,000 | 2.9 ms | 2.7 ms | 2.8 ms | 2.7 ms |

An earlier version trusted its predictions and never left the wrong choice in the third phase. It ran everything together, which kept the database busy. The explored checks were then slow too, so running them one by one was predicted to take 33 ms. In reality it took 12 ms. That is why every new way now gets a trial on real inputs.

## Where the prediction is off

The four filters share work. Datatrove keeps the last few texts it split into words, so the first filter to split a page pays for it and the next ones reuse it. A check then costs more when it runs first, which recorded durations cannot show. That is the likely cause of the gap between 84% and 78%.

A separate test measured this sharing on 1,000 of the extracted pages, with and without the words already split:

| Filter | Words not yet split | Words already split |
| --- | --- | --- |
| Gopher quality | 5.57 ms per page | 0.30 ms per page |
| Gopher repetition | 6.46 ms per page | 1.68 ms per page |
| FineWeb | 3.71 ms per page | 3.44 ms per page |
| C4 | 7.18 ms per page | 7.21 ms per page |

The two Gopher filters gain the most. The C4 filter doesn't split the page into words, and the FineWeb filter only does so for pages that pass its first tests. The C4 filter also edits the text, so a filter after it can't reuse the words split before it.

When checks share work, trust [`compare`](../reference/python.md#anyall.compare) over the prediction.

## What the iterable costs

With three checks that do almost nothing, `all(small_checks(x))` takes about 4 µs per input, against 0.1 µs for `one(x) and two(x) and three(x)`. That does not matter for checks that take a millisecond. For checks that only compare values, plain Python is faster.

## Run it yourself

The scripts are in `benchmarks`. Those that start with `web_text` need a file from the C4 dataset, and `postgres.py` needs a database.
