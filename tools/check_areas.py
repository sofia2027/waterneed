"""How exact is the number of people in an area? It asks for areas whose official count is known.

python tools/check_areas.py [seed] [areas per country]

Each area is made of 3 to 50 neighbouring towns, drawn at random. Its real outline goes into the library like
the shape of any user, and the answer is compared with the official counts of these towns, added up.
Needs the border files of tools/borders.py and the population map (internet).
"""

import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
from sources import ROOT

sys.path.insert(0, str(ROOT / "src"))
import waterneed as wn  # noqa: E402
from waterneed import counting, places  # noqa: E402

COUNTRIES = ["PL", "IT", "FR", "BR", "US", "DE", "NO", "PT"]


def check(country: str, seed: int, many: int) -> pd.DataFrame:
    warnings.filterwarnings("ignore")
    towns = places.table()
    towns = towns[(towns.country == country) & (towns.level == places.TOWN) & (towns.people > 0)]
    borders = gpd.read_parquet(ROOT / f"build/borders/{country}.parquet")
    borders = borders[borders.code.isin(towns.code)].set_index("code")
    edges = borders.bounds.groupby(level=0).mean()
    towns = towns.set_index("code").loc[edges.index]
    x, y = (edges.minx + edges.maxx).to_numpy() / 2, (edges.miny + edges.maxy).to_numpy() / 2
    year = int(towns.people_year.mode()[0])
    draw = np.random.default_rng([seed, COUNTRIES.index(country)])
    out, matched = [], counting.people
    for _ in range(many):
        start, size = draw.integers(len(towns)), int(round(np.exp(draw.uniform(np.log(3), np.log(50)))))
        group = np.argsort(np.hypot(x - x[start], y - y[start]))[:size]
        if (towns.people_year.iloc[group] != year).any():
            continue
        shape = gpd.GeoSeries([borders.geometry.loc[towns.index[group]].union_all()], crs=borders.crs)
        official = int(towns.people.iloc[group].sum())
        ours = wn.people(shape, year=year)
        counting.people = counting.on_map  # the same shape on the map alone, without the official counts
        alone = wn.people(shape, year=year)
        counting.people = matched
        out.append((country, size, official, ours, alone))
    return pd.DataFrame(out, columns=["country", "towns", "official", "waterneed", "map alone"])


if __name__ == "__main__":
    seed, many = (int(x) for x in (sys.argv[1:] + ["1", "25"][len(sys.argv) - 1:]))
    with ProcessPoolExecutor(len(COUNTRIES)) as pool:
        t = pd.concat(pool.map(check, COUNTRIES, [seed] * 8, [many] * 8), ignore_index=True)
    off = pd.DataFrame({name: (t[name] / t.official - 1).abs() * 100 for name in ("waterneed", "map alone")})
    print(f"{len(t)} areas with {t.official.min():,} to {t.official.max():,} people, {t.official.median():,.0f} in the middle one. In % off:")
    for name, rows in [("all", t.index == t.index), *((c, t.country == c) for c in COUNTRIES), ("up to 20,000 people", t.official <= 20_000), ("more", t.official > 20_000)]:
        q = off[rows].quantile([0.5, 0.9, 1])
        print(f"  {name:20} {rows.sum():4} areas   waterneed {q.waterneed[0.5]:4.1f} (nine in ten within {q.waterneed[0.9]:4.1f}, largest {q.waterneed[1]:5.1f})"
              f"   map alone {q['map alone'][0.5]:4.1f} ({q['map alone'][0.9]:4.1f}, {q['map alone'][1]:5.1f})")
    worst = t.assign(off=off.waterneed.round(1)).sort_values("off", ascending=False).head(6)
    print(worst.to_string(index=False))
