"""Load the source files (all, or the ones named). Run: python tools/fetch.py [name ...]"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor

import sources


def one(name: str) -> str:
    start = time.time()
    try:
        return f"{name}: {sources.file(name).stat().st_size / 1e6:.1f} MB, {time.time() - start:.0f} s"
    except Exception as problem:  # a tool for the maintainer: show every problem, go on with the next file
        return f"{name}: {type(problem).__name__} {str(problem)[:120]}"


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        for line in pool.map(one, sys.argv[1:] or sources.FILES):
            print(line, flush=True)
