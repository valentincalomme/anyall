# Results

The package makes two claims: the predicted saving matches the real one, and the saving can be worth having. Both were measured on 28 December 2026, with Python 3.13 on a 4-core Linux machine.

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

## Where the prediction is off

The four filters share work: three of them split the page into words, and the first to do so caches the result for the others. A check then costs more when it runs first, which recorded durations cannot show. That is the likely cause of the gap between 85% and 78%. When checks share work, trust [`compare`](reference.md#compare) over the prediction.

## Run it yourself

The scripts are `benchmarks/simulated.py` and `benchmarks/web_text.py`. The second one needs a file from the C4 dataset.
