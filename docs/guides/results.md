---
render_macros: true
---

# Results

{# The numbers come from benchmarks/results.json, which the scripts next to it write. #}
{% set simulated = results.simulated %}
{% set web = results.web_text %}
{% set usual = results.extracted_pages["as in the pipeline"] %}
{% set fastest = results.extracted_pages.fastest %}
{% set plans = results.web_text_plan %}
{% set paid = results.simulated_plan %}
{% set split = results.when_to_split %}
{% set database = results.postgres %}
{% set drift = results.drift %}
{% set moving = results.async_drift %}
{% set tuning = results.tuning_overhead %}
{% set words = results.shared_words %}

These measurements answer two questions: does the predicted saving match the real one, and how large is it, if there is one? [Run it yourself](#run-it-yourself) says when and where each was made.

## Simulated checks

These checks sleep for a fixed time and fail at a set rate. The order was suggested from {{ number(simulated.any.profiled) }} inputs. The current and suggested orders were then timed on {{ number(simulated.any.timed) }} other inputs, half of them for each order.

| Scenario | Predicted time per input | Measured time per input | Predicted saving | Measured saving |
| --- | --- | --- | --- | --- |
| `all`, a cheap check that often fails comes last | {{ number(simulated["many rejections"].predicted_current_ms, 2) }} to {{ number(simulated["many rejections"].predicted_best_ms, 2) }} ms | {{ number(simulated["many rejections"].current_ms, 2) }} to {{ number(simulated["many rejections"].best_ms, 2) }} ms | {{ change(simulated["many rejections"].predicted_current_ms, simulated["many rejections"].predicted_best_ms) }} | {{ change(simulated["many rejections"].current_ms, simulated["many rejections"].best_ms) }} |
| `any`, the slowest check comes first | {{ number(simulated["any"].predicted_current_ms, 2) }} to {{ number(simulated["any"].predicted_best_ms, 2) }} ms | {{ number(simulated["any"].current_ms, 2) }} to {{ number(simulated["any"].best_ms, 2) }} ms | {{ change(simulated["any"].predicted_current_ms, simulated["any"].predicted_best_ms) }} | {{ change(simulated["any"].current_ms, simulated["any"].best_ms) }} |
| `all`, almost nothing fails | {{ number(simulated["few rejections"].predicted_current_ms, 2) }} to {{ number(simulated["few rejections"].predicted_best_ms, 2) }} ms | {{ number(simulated["few rejections"].current_ms, 2) }} to {{ number(simulated["few rejections"].best_ms, 2) }} ms | {{ change(simulated["few rejections"].predicted_current_ms, simulated["few rejections"].predicted_best_ms) }} | {{ change(simulated["few rejections"].current_ms, simulated["few rejections"].best_ms) }} |
| `all`, failures overlap | {{ number(simulated["overlapping failures"].predicted_current_ms, 2) }} ms, no change | {{ number(simulated["overlapping failures"].current_ms, 2) }} and {{ number(simulated["overlapping failures"].best_ms, 2) }} ms | {{ change(simulated["overlapping failures"].predicted_current_ms, simulated["overlapping failures"].predicted_best_ms) }} | {{ change(simulated["overlapping failures"].current_ms, simulated["overlapping failures"].best_ms) }} (same order twice, so this is noise) |

When almost every input passes, every check has to run, so no order helps.

## Real filters on real web pages

This case uses four published quality filters from [datatrove](https://github.com/huggingface/datatrove), in the order used by the [FineWeb pipeline](https://github.com/huggingface/datatrove/blob/main/examples/fineweb.py). They ran on raw English web pages from the [C4 dataset](https://huggingface.co/datasets/allenai/c4) (`en.noclean`). The order was suggested from {{ number(web["all four"].profiled) }} pages and timed on {{ number(web["all four"].pages) }} others, three times per order, each time in a new process. The table shows the median.

| Filters | Current order | Suggested order | Predicted saving | Measured saving |
| --- | --- | --- | --- | --- |
| All four | {{ number(web["all four"].current_ms, 1) }} ms per page | {{ number(web["all four"].suggested_ms, 1) }} ms per page | {{ change(web["all four"].predicted_current_ms, web["all four"].predicted_suggested_ms) }} | {{ change(web["all four"].current_ms, web["all four"].suggested_ms) }} |
| Without the FineWeb filter | {{ number(web["without fineweb_quality"].suggested_ms, 1) }} to {{ number(web["without fineweb_quality"].current_ms, 1) }} ms per page | no change | {{ change(web["without fineweb_quality"].predicted_current_ms, web["without fineweb_quality"].predicted_suggested_ms) }} | none, the order is the same |

Both orders kept the same {{ number(web["all four"].kept) }} pages. Here every filter got the original text, so none could affect another. Almost all of the gain comes from moving one filter: the FineWeb filter is by far the cheapest, rejects {{ percent(web["all four"].rejected.fineweb_quality) }} of these pages and came last.

!!! warning "This is not a speed-up of the FineWeb pipeline"
    The real pipeline first removes page menus and other clutter, and its C4 filter edits the text that the next filter sees. The next test shows what that changes.

### The same filters as the real pipeline runs them

This test used {{ number(usual.pages) }} English pages from [a public dataset](https://huggingface.co/datasets/kuluruvineeth/common-crawl-20-warcs-en-te) from which clutter was already removed. The filters ran one after the other on the same text, so the edits of the C4 filter reached the filters after it. The table shows the median of three runs.

| Order | Time per page | Pages kept |
| --- | --- | --- |
| As in the FineWeb pipeline | {{ number(usual.ms_per_page, 1) }} ms | {{ number(usual.kept) }} |
| FineWeb filter first, C4 filter last | {{ number(fastest.ms_per_page, 1) }} ms, {{ change(usual.ms_per_page, fastest.ms_per_page) }} less | {{ number(fastest.kept) }} |

The faster order is not the same filter. It dropped {{ number(fastest.lost) }} pages that the pipeline keeps and kept {{ number(fastest.added) }} others, together {{ percent((fastest.lost + fastest.added) / usual.kept, 1) }} of the kept pages. All 24 orders were tried on 1,000 pages. The only one that kept exactly the same pages was not faster.

The gain was also smaller to begin with. The FineWeb filter rejected {{ percent(usual.rejected.fineweb) }} of the pages that reached it, against {{ percent(web["all four"].rejected.fineweb_quality) }} of the raw pages above. So for this pipeline, the order is best left as it is.

## Plans compared with one good order

**Real filters: no extra gain.** The plan could split on the length and the number of lines of a page. It was made from {{ number(plans["all four"].planned) }} pages and timed on {{ number(plans["all four"].timed) }} others.

| Filters | Written order | Best order | Plan with properties |
| --- | --- | --- | --- |
| All four | {{ number(plans["all four"].written_ms, 1) }} ms | {{ number(plans["all four"].best_ms, 1) }} ms | {{ number(plans["all four"].plan_ms, 1) }} ms, the same order |
| Without the FineWeb filter | {{ number(plans["without fineweb_quality"].written_ms, 1) }} ms | {{ number(plans["without fineweb_quality"].best_ms, 1) }} ms, the written order | {{ number(plans["without fineweb_quality"].plan_ms, 1) }} ms |

In the second row the plan expected {{ change(plans["without fineweb_quality"].expected_written_ms, plans["without fineweb_quality"].expected_plan_ms) }} less time by splitting on both properties. The measured difference is {{ change(plans["without fineweb_quality"].written_ms, plans["without fineweb_quality"].plan_ms) }}, the same as between two runs of the written order. This is why a plan with properties has to be at least 5% better before it is chosen. The benchmark turns that rule off to show what happens without it.

**Simulated paid checks: a further {{ change(paid["without properties"].cost, paid["with length"].cost) }}.** This made-up case was built to suit plans: long and short messages fail for different reasons, and two of the four checks are expensive. The plan was made from {{ number(paid["written order"].planned) }} messages, and every call was counted on {{ number(paid["written order"].timed) }} others. Costs are in made-up units.

| Version | Expected cost per message | Measured cost per message | Measured saving |
| --- | --- | --- | --- |
| Written order | {{ number(paid["written order"].expected_cost, 3) }} | {{ number(paid["written order"].cost, 3) }} | |
| Plan without properties | {{ number(paid["without properties"].expected_cost, 3) }} | {{ number(paid["without properties"].cost, 3) }} | {{ change(paid["written order"].cost, paid["without properties"].cost) }} |
| Plan with length | {{ number(paid["with length"].expected_cost, 3) }} | {{ number(paid["with length"].cost, 3) }} | {{ change(paid["written order"].cost, paid["with length"].cost) }} |

Finding a good order brings most of the gain.

## When a split on a property pays off

A split helps only if the property predicts a different best order. If run times and results are about the same for all inputs, there is nothing to gain. Different run times alone are not enough either: the order has to change, and enough inputs have to fail for the order to matter.

This was tested with two simulated checks and two equally common kinds of input. Each plan was made from 1,000 inputs and timed on 2,000 others.

| What differs between the kinds | Did the plan split? | Best single order | Plan | Extra saving |
| --- | --- | --- | --- | --- |
| Nothing | {{ "yes" if split["nothing differs"].splits else "no" }} | {{ number(split["nothing differs"].best_order_ms, 2) }} ms | {{ number(split["nothing differs"].plan_ms, 2) }} ms | {{ change(split["nothing differs"].best_order_ms, split["nothing differs"].plan_ms) if split["nothing differs"].splits else "none" }} |
| Run times, but the best order stays the same | {{ "yes" if split["run times differ, the best order does not"].splits else "no" }} | {{ number(split["run times differ, the best order does not"].best_order_ms, 2) }} ms | {{ number(split["run times differ, the best order does not"].plan_ms, 2) }} ms | {{ change(split["run times differ, the best order does not"].best_order_ms, split["run times differ, the best order does not"].plan_ms) if split["run times differ, the best order does not"].splits else "none" }} |
| Run times, and the best order changes; each check fails 30% | {{ "yes" if split["run times change the best order, 30% fail"].splits else "no" }} | {{ number(split["run times change the best order, 30% fail"].best_order_ms, 2) }} ms | {{ number(split["run times change the best order, 30% fail"].plan_ms, 2) }} ms | {{ change(split["run times change the best order, 30% fail"].best_order_ms, split["run times change the best order, 30% fail"].plan_ms) if split["run times change the best order, 30% fail"].splits else "none" }} |
| Run times, and the best order changes; each check fails 70% | {{ "yes" if split["run times change the best order, 70% fail"].splits else "no" }} | {{ number(split["run times change the best order, 70% fail"].best_order_ms, 2) }} ms | {{ number(split["run times change the best order, 70% fail"].plan_ms, 2) }} ms | {{ change(split["run times change the best order, 70% fail"].best_order_ms, split["run times change the best order, 70% fail"].plan_ms) if split["run times change the best order, 70% fail"].splits else "none" }} |
| Results, and the best order changes | {{ "yes" if split["results change the best order"].splits else "no" }} | {{ number(split["results change the best order"].best_order_ms, 2) }} ms | {{ number(split["results change the best order"].plan_ms, 2) }} ms | {{ change(split["results change the best order"].best_order_ms, split["results change the best order"].plan_ms) if split["results change the best order"].splits else "none" }} |
| Both, and the best order changes | {{ "yes" if split["both change the best order"].splits else "no" }} | {{ number(split["both change the best order"].best_order_ms, 2) }} ms | {{ number(split["both change the best order"].plan_ms, 2) }} ms | {{ change(split["both change the best order"].best_order_ms, split["both change the best order"].plan_ms) if split["both change the best order"].splits else "none" }} |

## Fan out or wait

Four queries check made-up orders in a PostgreSQL 16 database with 3.5 million rows, on the same machine as the client. For the remote case, 5 ms was added to every query. Plans were made from {{ number(database["5 ms away, 1 at a time"].planned) }} orders. Each version was then timed on {{ number(database["5 ms away, 1 at a time"].timed) }} other orders.

| Queries | Orders at a time | Written order | All together | What the plan chose | Saving |
| --- | --- | --- | --- | --- | --- |
| 5 ms away | 1 | {{ number(database["5 ms away, 1 at a time"].tried.written_ms, 1) }} ms | {{ number(database["5 ms away, 1 at a time"].predicted_only.plan_ms, 1) }} ms | {{ number(database["5 ms away, 1 at a time"].tried.plan_ms, 1) }} ms, all together | {{ change(database["5 ms away, 1 at a time"].tried.written_ms, database["5 ms away, 1 at a time"].tried.plan_ms) }} |
| 5 ms away | 16 | {{ number(database["5 ms away, 16 at a time"].tried.written_ms, 1) }} ms | {{ number(database["5 ms away, 16 at a time"].predicted_only.plan_ms, 1) }} ms | {{ number(database["5 ms away, 16 at a time"].tried.plan_ms, 1) }} ms, two one by one, then two together | {{ change(database["5 ms away, 16 at a time"].tried.written_ms, database["5 ms away, 16 at a time"].tried.plan_ms) }} |
| Same machine | 1 | {{ number(database["0 ms away, 1 at a time"].tried.written_ms, 1) }} ms | {{ number(database["0 ms away, 1 at a time"].predicted_only.plan_ms, 1) }} ms | {{ number(database["0 ms away, 1 at a time"].tried.plan_ms, 1) }} ms, the written order | none |
| Same machine | 16 | {{ number(database["0 ms away, 16 at a time"].tried.written_ms, 1) }} ms | {{ number(database["0 ms away, 16 at a time"].predicted_only.plan_ms, 1) }} ms | {{ number(database["0 ms away, 16 at a time"].tried.plan_ms, 1) }} ms, one by one in another order | {{ change(database["0 ms away, 16 at a time"].tried.written_ms, database["0 ms away, 16 at a time"].tried.plan_ms) }} |

Going by checks that were timed one at a time, running everything together should have been the fastest in all four rows. On the same machine it was {{ change(database["0 ms away, 1 at a time"].predicted_only.written_ms, database["0 ms away, 1 at a time"].predicted_only.plan_ms) }} and {{ change(database["0 ms away, 16 at a time"].predicted_only.written_ms, database["0 ms away, 16 at a time"].predicted_only.plan_ms) }} slower than the written order. There is almost nothing to wait for there, and every extra or cancelled query is work for the same processor. That is why `aio.plan` runs its best options for real before it suggests one.

## Self-tuning

New accounts are checked against a SQLite table and a list of 60 blocked words. The table starts with 200 accounts, grows to 20,000, and then gets an index. Each phase has {{ number(drift["200 accounts"].inputs) }} inputs, and every version saw the same ones. Times are per input.

| Phase | Fixed order | Self-tuning | Always the best order |
| --- | --- | --- | --- |
| 200 accounts | {{ number(drift["200 accounts"].fixed_us, 1) }} µs | {{ number(drift["200 accounts"].self_tuning_us, 1) }} µs | {{ number(drift["200 accounts"].best_us, 1) }} µs |
| 20,000 accounts | {{ number(drift["20,000 accounts"].fixed_us) }} µs | {{ number(drift["20,000 accounts"].self_tuning_us) }} µs | {{ number(drift["20,000 accounts"].best_us) }} µs |
| 20,000 accounts, with an index | {{ number(drift["with an index"].fixed_us, 1) }} µs | {{ number(drift["with an index"].self_tuning_us, 1) }} µs | {{ number(drift["with an index"].best_us, 1) }} µs |

The fixed order was the best one for the first phase. With the large table, self-tuning was {{ change(drift["20,000 accounts"].fixed_us, drift["20,000 accounts"].self_tuning_us) }} faster than that and {{ change(drift["20,000 accounts"].best_us, drift["20,000 accounts"].self_tuning_us) }} slower than the best order. When the fixed order was already right, self-tuning was {{ change(drift["200 accounts"].best_us, drift["200 accounts"].self_tuning_us) }} and {{ change(drift["with an index"].best_us, drift["with an index"].self_tuning_us) }} slower, because the checks themselves take so little time. It changed the order after about {{ number(drift["20,000 accounts"].changed_after) }} inputs in the second phase and {{ number(drift["with an index"].changed_after) }} in the third.

With three trivial checks, a usual input takes {{ number(tuning["three checks"].usual_us, 1) }} µs instead of {{ number(tuning["three checks"].fixed_us, 1) }} µs, and an explored one {{ number(tuning["three checks"].explored_us, 1) }} µs. A search for a better order takes {{ number(tuning["search with 7 checks"].search_ms, 1) }} ms with seven checks, and {{ number(tuning["search with 14 checks"].search_ms, 1) }} ms with fourteen, where a heuristic takes over.

### Async checks

The four queries from [Fan out or wait](#fan-out-or-wait), on a database that changes. One set of self-tuning checks, with `parallel=4`, kept what it learned from phase to phase. In each phase it got the number of orders in the second column. The other versions then ran on the second half of those. Times are per order, from one run.

| Phase | Orders | Written order | Plan made for this phase | Self-tuning, first half | Self-tuning, second half |
| --- | --- | --- | --- | --- | --- |
| 5 ms away, one at a time | {{ number(moving["5 ms away, 1 at a time"].orders) }} | {{ number(moving["5 ms away, 1 at a time"].written_ms, 1) }} ms | {{ number(moving["5 ms away, 1 at a time"].plan_ms, 1) }} ms | {{ number(moving["5 ms away, 1 at a time"].first_half_ms, 1) }} ms | {{ number(moving["5 ms away, 1 at a time"].second_half_ms, 1) }} ms |
| 5 ms away, 16 at a time | {{ number(moving["5 ms away, 16 at a time"].orders) }} | {{ number(moving["5 ms away, 16 at a time"].written_ms, 1) }} ms | {{ number(moving["5 ms away, 16 at a time"].plan_ms, 1) }} ms | {{ number(moving["5 ms away, 16 at a time"].first_half_ms, 1) }} ms | {{ number(moving["5 ms away, 16 at a time"].second_half_ms, 1) }} ms |
| Same machine, 16 at a time | {{ number(moving["0 ms away, 16 at a time"].orders) }} | {{ number(moving["0 ms away, 16 at a time"].written_ms, 1) }} ms | {{ number(moving["0 ms away, 16 at a time"].plan_ms, 1) }} ms | {{ number(moving["0 ms away, 16 at a time"].first_half_ms, 1) }} ms | {{ number(moving["0 ms away, 16 at a time"].second_half_ms, 1) }} ms |
| Same machine, one at a time | {{ number(moving["0 ms away, 1 at a time"].orders) }} | {{ number(moving["0 ms away, 1 at a time"].written_ms, 1) }} ms | {{ number(moving["0 ms away, 1 at a time"].plan_ms, 1) }} ms | {{ number(moving["0 ms away, 1 at a time"].first_half_ms, 1) }} ms | {{ number(moving["0 ms away, 1 at a time"].second_half_ms, 1) }} ms |

An earlier version trusted its predictions and never left the wrong choice in the third phase. It ran everything together, which kept the database busy. The explored checks were then slow too, so running them one by one was predicted to take 33 ms. In reality it took 12 ms. That is why every new way now gets a trial on real inputs.

## Where the prediction is off

The four filters share work. Datatrove keeps the last few texts it split into words, so the first filter to split a page pays for it and the next ones reuse it. A check then costs more when it runs first, which recorded durations cannot show. That is the likely cause of the gap between {{ change(web["all four"].predicted_current_ms, web["all four"].predicted_suggested_ms) }} and {{ change(web["all four"].current_ms, web["all four"].suggested_ms) }}.

A separate test measured this sharing on {{ number(words.c4.pages) }} of the extracted pages, with and without the words already split:

| Filter | Words not yet split | Words already split |
| --- | --- | --- |
| Gopher quality | {{ number(words.gopher_qual.not_split_ms, 2) }} ms per page | {{ number(words.gopher_qual.split_ms, 2) }} ms per page |
| Gopher repetition | {{ number(words.gopher_rep.not_split_ms, 2) }} ms per page | {{ number(words.gopher_rep.split_ms, 2) }} ms per page |
| FineWeb | {{ number(words.fineweb.not_split_ms, 2) }} ms per page | {{ number(words.fineweb.split_ms, 2) }} ms per page |
| C4 | {{ number(words.c4.not_split_ms, 2) }} ms per page | {{ number(words.c4.split_ms, 2) }} ms per page |

The two Gopher filters gain the most. The C4 filter doesn't split the page into words, and the FineWeb filter only does so for pages that pass its first tests. The C4 filter also edits the text, so a filter after it can't reuse the words split before it.

When checks share work, trust [`compare`](../reference/python.md#anyall.compare) over the prediction.

## What the iterable costs

With three checks that do almost nothing, `all(small_checks(x))` takes about {{ number(results.overhead["three checks"].checks_us) }} µs per input, against {{ number(results.overhead["three checks"].plain_us, 1) }} µs for `one(x) and two(x) and three(x)`. That does not matter for checks that take a millisecond. For checks that only compare values, plain Python is faster.

## Run it yourself

The scripts are in [`benchmarks`](https://github.com/valentincalomme/anyall/tree/main/benchmarks), and what they measured is in `results.json` there. These pages read it:

{{ measured() }}

Those that start with `web_text` need a file from the C4 dataset, and `postgres.py` needs a database.
