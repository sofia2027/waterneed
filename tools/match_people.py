"""How many people does the population map show in each place? With this, the map is matched to the official counts.

python tools/match_people.py 2025   ->   build/on_map/2025.npy, the people per place on the map of that year
python tools/match_people.py        ->   src/waterneed/data/places.csv.xz, the finished table
"""

import sys
import time

import numpy as np
import pandas as pd
from sources import ROOT

sys.path.insert(0, str(ROOT / "src"))
from waterneed import population, squares  # noqa: E402

OUT = ROOT / "build" / "on_map"


def table() -> pd.DataFrame:
    return pd.read_csv(ROOT / "build/places.csv", dtype={"code": str}, keep_default_na=False, na_values=[""])


def count(year: int) -> None:
    start = time.time()
    total = np.zeros(len(table()) + 1)
    keys = [(int(x), int(y)) for x, y in squares._grid()["tiles"]]
    for key, people in population.tiles(keys, year):
        total += np.bincount(squares.tile(*key).ravel(), people.ravel(), len(total))
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / f"{year}.npy", total)
    print(f"{year}: {total.sum():,.0f} people on {len(keys)} tiles, {total[0]:,.0f} of them in no place, {time.time() - start:.0f} s", flush=True)


def at(years: pd.Series) -> np.ndarray:
    """The people of each place on the map, in the year of its official count."""
    maps = {int(p.stem): np.load(p) for p in OUT.glob("*.npy")}
    out = np.full(len(years), np.nan)
    for year in years.dropna().unique():
        before = int(year) // 5 * 5
        share = (year - before) / 5
        here = maps[before] * (1 - share) + (maps[before + 5] * share if share else 0)
        rows = np.flatnonzero(years == year)
        out[rows] = here[rows + 1]
    return out


def finish() -> None:
    t = table()
    parts = t.id.isin(t.parent)  # a place with smaller places in it: its people are the people of these places
    t["on_map"] = np.where(parts, np.nan, at(t.people_year))
    towns = t[t.on_map.notna()]
    few = towns[towns.on_map < 20]
    print(f"{len(towns)} places with a count; fewer than 20 people on the map: {len(few)}, with {few.people.sum():,.0f} people by the count")
    print(few.nlargest(12, "people")[["country", "code", "name", "people", "on_map"]].to_string())
    ratio = towns[towns.on_map >= 20].assign(ratio=lambda x: x.people / x.on_map)
    print(ratio.groupby(["country", "level"]).ratio.describe(percentiles=[.05, .5, .95]).round(2).to_string())
    print(ratio[ratio.people > 20_000].sort_values("ratio")[["country", "code", "name", "people", "on_map", "ratio"]].iloc[[0, 1, 2, 3, 4, 5, -6, -5, -4, -3, -2, -1]].to_string())
    t["on_map"] = t.on_map.round(1)
    path = ROOT / "src/waterneed/data/places.csv.xz"
    t.drop(columns="id").to_csv(path, index=False, compression={"method": "xz", "preset": 9}, lineterminator="\n")
    print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    for year in sys.argv[1:]:
        count(int(year))
    if not sys.argv[1:]:
        finish()
