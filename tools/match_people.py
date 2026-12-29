"""How many people does the population map show in each place? With this, the map is matched to the official counts.

python tools/match_people.py 2025 ...   ->   build/on_map/2025.npy, the people per place on the map of that year (about 2 minutes each)
python tools/match_people.py            ->   src/waterneed/data/on_map.npz and places.csv.xz, the finished tables
"""

import sys
import time

import numpy as np
import pandas as pd
from sources import ROOT

sys.path.insert(0, str(ROOT / "src"))
from waterneed import counting, population, squares  # noqa: E402

OUT = ROOT / "build" / "on_map"
YEARS = range(population.FIRST, population.LAST + 1, population.STEP)


def table() -> pd.DataFrame:
    return pd.read_csv(ROOT / "build/places.csv", dtype={"code": str}, keep_default_na=False, na_values=[""])


def count(year: int, keys: list | None = None) -> np.ndarray:
    total = np.zeros(len(table()) + 1)
    keys = [(int(x), int(y)) for x, y in squares._grid()["tiles"]] if keys is None else keys
    for key, people in population.tiles(keys, year):
        total += np.bincount(squares.tile(*key).ravel(), people.ravel(), len(total))
    return total


def finish() -> None:
    t = table()
    maps = np.column_stack([np.load(OUT / f"{year}.npy") for year in YEARS])
    path = counting.FILE
    np.savez_compressed(path, packed=counting.pack(maps), years=np.array(YEARS, "int16"))
    counting._maps.cache_clear()
    off = np.abs(counting._maps()[0] - maps) / (maps + 1)
    print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB, at most {off.max():.2%} off")
    path = ROOT / "src/waterneed/data/places.csv.xz"
    t.drop(columns="id").to_csv(path, index=False, compression={"method": "xz", "preset": 9}, lineterminator="\n")
    print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB")
    check(t, maps)


def check(t: pd.DataFrame, maps: np.ndarray) -> None:
    """The official counts against the people on the map in the same year."""
    single = t[t.people.notna() & ~t.id.isin(t.parent)].copy()
    single["on_map"] = 0.0
    for year in single.people_year.unique():
        rows = single.people_year == year
        single.loc[rows, "on_map"] = counting._at(maps, np.array(YEARS), year)[single.id[rows]]
    few = single[single.on_map < counting.FEW]
    print(f"{len(single)} places with a count; fewer than {counting.FEW} people on the map: {len(few)}, with {few.people.sum():,.0f} people by the count")
    ratio = single[single.on_map >= counting.FEW].assign(ratio=lambda x: x.people / x.on_map)
    print(ratio.groupby(["country", "level"]).ratio.describe(percentiles=[.05, .5, .95]).round(2).to_string())
    big = ratio[ratio.people > 20_000].sort_values("ratio")[["country", "code", "name", "people", "on_map", "ratio"]]
    print(pd.concat([big.head(5), big.tail(5)]).to_string())


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for year in sys.argv[1:]:
        start = time.time()
        total = count(int(year))
        np.save(OUT / f"{year}.npy", total)
        print(f"{year}: {total.sum():,.0f} people, {total[0]:,.0f} of them in no place, {time.time() - start:.0f} s", flush=True)
    if not sys.argv[1:]:
        finish()
