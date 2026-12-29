"""How far off would simpler ways be? This needs only the library, no internet.

python benchmarks/how_far_off.py

1. One number for the whole country, instead of the town's own number.
2. The population map alone, instead of the official count.
"""

import numpy as np
import pandas as pd

import waterneed as wn
from waterneed import counting, places


def table(off: pd.Series, by: pd.Series) -> pd.DataFrame:
    """The typical difference (the middle town), and the one that nine in ten towns stay below, in percent."""
    q = off.groupby(by).quantile([0.5, 0.9]).unstack()
    out = pd.DataFrame({"towns": off.groupby(by).size(), "typically": q[0.5] * 100, "nine in ten within": q[0.9] * 100})
    return out.round(0).astype(int).sort_values("typically", ascending=False)


def one_number() -> pd.DataFrame:
    t = wn.per_person()
    t = t[(t.litres_from == "own") & t.region.notna() & t.people.notna()]
    water = (t.used * t.people).groupby(t.country).sum() / t.people.groupby(t.country).sum()
    return table((t.country.map(water) / t.used - 1).abs(), t.country)


def map_alone() -> pd.DataFrame:
    t = places.table()
    t = t[(t.level == places.TOWN) & (t.people > 0)]
    seen = pd.Series(np.nan, t.index)
    for year in t.people_year.unique():
        rows = t.index[t.people_year == year]
        seen[rows] = counting.on_map(int(year))[rows]
    return table((seen / t.people - 1).abs(), t.country.map(places.country_name))


if __name__ == "__main__":
    print("One number for the whole country instead of the town's own, % off:")
    print(one_number().to_string())
    print("\nThe population map alone instead of the official count, % off:")
    print(map_alone().to_string())
