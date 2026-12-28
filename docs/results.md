# Results

These measurements answer two questions: does the predicted saving match the real one, and is it worth having? They were made on 28 December 2026, with Python 3.13 on a 4-core Linux machine.

## Simulated checks

These checks sleep for a fixed time and fail at a set rate. The order was suggested from 1,500 inputs. The current and suggested orders were then timed on 6,000 other inputs, 3,000 for each order.

| Scenario | Predicted time per input | Measured time per input | Predicted saving | Measured saving |
| --- | --- | --- | --- | --- |
| `all_of`, a cheap check that often fails comes last | 5.28 to 3.80 ms | 5.36 to 3.84 ms | 28% | 28% |
| `any_of`, the slowest check comes first | 3.50 to 1.58 ms | 3.52 to 1.53 ms | 55% | 57% |
| `all_of`, almost nothing fails | 5.53 to 5.46 ms | 5.57 to 5.52 ms | 1% | 1% |
| `all_of`, failures overlap | 3.94 ms, no change | 3.96 and 3.91 ms | 0% | 1% (same order twice, so this is noise) |

When almost every input passes, every check has to run, so no order helps.

## Real filters on real web pages

This case uses four published quality filters from [datatrove](https://github.com/huggingface/datatrove), in the order used by the [FineWeb pipeline](https://github.com/huggingface/datatrove/blob/main/examples/fineweb.py). They ran on raw English web pages from the [C4 dataset](https://huggingface.co/datasets/allenai/c4) (`en.noclean`). The order was suggested from 2,000 pages and timed on 2,500 others, three times per order, each time in a new process. The table shows the median.

| Filters | Current order | Suggested order | Predicted saving | Measured saving |
| --- | --- | --- | --- | --- |
| All four | 14.9 ms per page | 3.2 ms per page | 85% | 78% |
| Without the FineWeb filter | 13.8 to 14.4 ms per page | no change | 0% | none, the order is the same |

Both orders kept the same number of pages. Almost all of the gain comes from moving one filter: the FineWeb filter is by far the cheapest, rejects 92% of these pages and came last.

!!! warning "This is not a speed-up of the FineWeb pipeline"
    The real pipeline first removes page menus and other clutter, so its last filter probably rejects fewer pages. Its earlier URL and language steps are left out here. Its C4 filter also edits the text that the next filter sees, so in the real pipeline the filters cannot simply change places.

## Plans compared with one good order

**Real filters: no extra gain.** The plan could split on the length and the number of lines of a page. It was made from 1,600 pages and timed on 1,600 others.

| Filters | Written order | Best order | Plan with properties |
| --- | --- | --- | --- |
| All four | 15.0 ms | 3.1 ms | 3.1 ms, the same order |
| Without the FineWeb filter | 13.9 ms | 13.8 ms, the written order | 13.7 ms |

In the second row the plan expected 3% less time by splitting on both properties. The measured difference is 1%, no more than between two runs of the same order. This is why a plan with properties has to be at least 5% better before it is chosen. The benchmark turns that rule off to show what happens without it.

**Simulated paid checks: a further 9%.** This made-up case was built to suit plans: long and short messages fail for different reasons, and two of the four checks are expensive. The plan was made from 2,000 messages, and every call was counted on 20,000 others. Costs are in made-up units.

| Version | Expected cost per message | Measured cost per message | Measured saving |
| --- | --- | --- | --- |
| Written order | 1.119 | 1.120 | |
| Plan without properties | 0.818 | 0.825 | 26% |
| Plan with length | 0.742 | 0.753 | 33% |

Finding a good order brings most of the gain. Properties add to it only when different inputs fail for different reasons.

## Where the prediction is off

The four filters share work: three of them split the page into words, and the first to do so caches the result for the others. A check then costs more when it runs first, which recorded durations cannot show. That is the likely cause of the gap between 85% and 78%. When checks share work, trust [`compare`](reference.md#compare) over the prediction.

## Run it yourself

The scripts are in `benchmarks`. Those that start with `web_text` need a file from the C4 dataset.
