"""Which way of moving a count to another year comes closest? Tested with an old and a newer count of the same towns.

python tools/check_moves.py

The first count of each town goes into the library as if there were no other, and is moved to the year of the second.
"""

import pandas as pd
from make_ranges import counting, moved_towns, old_counts

PAIRS = [("IT", 2019, 2026), ("US", 2021, 2025), ("FR", 2025, 2015), ("FR", 2025, 1990)]
WAYS = {"with the change of the region": 0, "region and a third of the town's own (waterneed)": counting.OWN, "with the change of the town": 1}


def main() -> None:
    counts, rows = old_counts(), []
    for country, a, b in PAIRS:
        for way, part in WAYS.items():
            counting.OWN = part
            d = moved_towns(counts, country, a, b)
            off = {"left as it is": (d.old / d.new - 1).abs()} if part == 0 else {}
            for name, x in (off | {way: (d.now / d.new - 1).abs()}).items():
                rows.append((f"{country} {a} to {b}, {len(d):,} towns", name, f"{x.median():.1%} / {x.quantile(0.9):.0%}"))
    t = pd.DataFrame(rows, columns=["", "way", "off"])
    print("Off by, in the middle town / nine in ten towns within:")
    print(t.pivot(index="", columns="way", values="off")[["left as it is", *WAYS]].to_string())


if __name__ == "__main__":
    main()
