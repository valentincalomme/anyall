"""How much the FineWeb filters gain when the page is already split into words.

Datatrove keeps the last few texts it split into words, so the first filter to
split a page pays for it and the next ones reuse it. This times each filter on
1,000 extracted pages twice: with that cache empty, and with the words already
split.

    uv run --group bench benchmarks/shared_words.py kept.parquet

The pages are the `kept` part of kuluruvineeth/common-crawl-20-warcs-en-te.
"""

import sys
from time import perf_counter

from datatrove.data import Document
from datatrove.utils import text
from extracted_pages import english_pages, filters
from results import save

PAGES = 1000


def main():
    pages = [doc.text for doc in english_pages(sys.argv[1], PAGES, seed=1)]
    steps = filters()
    for page in pages[:100]:  # load the tokenizers
        for step in steps.values():
            step.filter(Document(text=page, id=""))
    cold = dict.fromkeys(steps, 0.0)
    warm = dict.fromkeys(steps, 0.0)
    for page in pages:
        for name, step in steps.items():
            text.split_into_parts.cache_clear()
            start = perf_counter()
            step.filter(Document(text=page, id=""))
            cold[name] += perf_counter() - start
        text.split_into_parts.cache_clear()
        text.split_into_words(page)
        for name, step in steps.items():
            start = perf_counter()
            step.filter(Document(text=page, id=""))
            warm[name] += perf_counter() - start
    for name in steps:
        not_split = cold[name] / PAGES * 1000
        split = warm[name] / PAGES * 1000
        print(f"{name:12} {not_split:6.2f} ms not yet split  {split:6.2f} ms already split")
        save("shared_words", name, pages=PAGES, not_split_ms=not_split, split_ms=split)


if __name__ == "__main__":
    main()
