"""How wide must the range around an answer be? Measured with official numbers, four reasons one by one.

python tools/make_ranges.py          ->   src/waterneed/data/ranges.csv
python tools/make_ranges.py check    ->   each country is left out once, and its towns are tested with the ranges of the others

age     The litres are of another year.               The same town in two years (years.py).
area    A wider place's number stands for the town.   Towns, regions and groups of towns against the average around them.
map     The people come from the map alone.           The map against the official count of the same year.
moved   The count comes from another year.            Old counts, moved by the library, against newer counts.

Each number is the natural logarithm of a factor. Nine in ten places are inside, and each country counts the same.
"""

import itertools
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import sources
from sources import ROOT
from tables import italy_people, number

sys.path.insert(0, str(ROOT / "src"))
from waterneed import counting, places, ranges  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
KEPT = ROOT / "build" / "range_samples.pkl"
EDGES = [0, 2e3, 1e4, 5e4, 2e5, 1e6, 1e11]
PEOPLE = [1e3, 5e3, 25e3, 1e5, 5e5, 3e6]  # the middle of each class
ENOUGH = 20
TOWNS = {"BR": "BR", "CT": "ES", "DE": "DE", "FR": "FR", "IT": "IT", "NO": "NO", "PL": "PL", "PT": "PT", "US": "US"}


def age() -> pd.DataFrame:
    """The change of the litres between two years: towns, their regions, and the whole country."""
    t = places.table()
    t = t[t.level == places.TOWN]
    out = []
    for name in ("NO", "PL", "PT", "DE", "CT", "IT", "FR"):
        if name == "FR":  # services, not towns
            d = pd.concat([pd.read_csv(ROOT / f"build/years/FR{y}.csv") for y in (16, 19, 22, 24)])
            d["parent"] = 0
        elif name == "CT":  # comarcas, not towns
            d = pd.read_csv(ROOT / "build/years/CT.csv", dtype={"code": str}).assign(parent=0)
        else:
            d = pd.read_csv(ROOT / f"build/years/{name}.csv", dtype={"code": str})
            of = t[t.country == TOWNS[name]].set_index("code")
            d["people"], d["parent"] = d.code.map(of.people), d.code.map(of.parent)
        d = d[(d.people > 0) & d.litres.between(places.LOW, places.HIGH)]
        wide = d.pivot_table(index="code", columns="year", values="litres")
        n, parent = d.groupby("code").people.last(), d.groupby("code").parent.last()
        for a, b in itertools.combinations(sorted(wide), 2):
            q = wide[[a, b]].dropna()
            m = n[q.index]
            sums = pd.DataFrame({"n": m, "a": q[a] * m, "b": q[b] * m})
            for group in (q.index, parent[q.index].to_numpy(), np.zeros(len(q))):
                g = sums.groupby(group).sum()
                out.append(pd.DataFrame({"country": name, "years": b - a, "people": g.n, "off": np.log(g.b / g.a)}))
    return pd.concat(out, ignore_index=True)


def near(points: np.ndarray, picked: np.ndarray, many: int) -> np.ndarray:
    away = ((points[picked, None] - points[None]) ** 2).sum(-1)
    return np.argpartition(away, many - 1, axis=1)[:, :many]


def area_and_map() -> tuple[pd.DataFrame, pd.DataFrame]:
    """The litres of towns and groups of towns against the average around them, and their people against the map."""
    t = places.table()
    maps, years = counting._maps()
    seen = np.full(len(t) + 1, np.nan)
    for year in t.people_year.dropna().unique():
        rows = t.index[t.people_year == year]
        seen[rows] = counting._at(maps, years, year)[rows]
    rng = np.random.default_rng(1)
    area, on_map = [], []
    for name, country in TOWNS.items():
        g = gpd.read_parquet(ROOT / f"build/borders/{name}.parquet").drop_duplicates("code").set_index("code")
        q = t[(t.country == country) & (t.level == places.TOWN) & (t.people > 0) & t.code.isin(g.index)]
        middle = g.geometry.loc[q.code].centroid
        points, n, m = np.c_[middle.x, middle.y], q.people.to_numpy(), seen[q.index]
        for many in (1, 3, 10, 30):
            picked = np.arange(len(q)) if many == 1 else rng.choice(len(q), min(500, len(q)), replace=False)
            group = picked[:, None] if many == 1 else near(points, picked, many)
            shown = m[group].sum(1)
            keep = shown >= counting.FEW
            on_map.append(pd.DataFrame({"country": name, "people": n[group].sum(1)[keep], "off": np.log(n[group].sum(1)[keep] / shown[keep])}))
        own = (q.step == "own").to_numpy()
        if not own.any():  # Catalonia
            continue
        n, water, points, parent = n[own], (q.people * q.litres).to_numpy()[own], points[own], q.parent.to_numpy()[own]
        _, region = np.unique(parent, return_inverse=True)
        region_n, region_water = np.bincount(region, n), np.bincount(region, water)
        def against(part_n, part_water, all_n, all_water, name=name):
            """A part against the rest of the wider place, because a place without a number isn't in the average either."""
            keep = all_n > part_n * 2
            rest = (all_water - part_water)[keep] / (all_n - part_n)[keep]
            area.append(pd.DataFrame({"country": name, "people": part_n[keep], "off": np.log(part_water[keep] / part_n[keep] / rest)}))
        against(n, water, n.sum(), water.sum())
        against(n, water, region_n[region], region_water[region])
        against(region_n, region_water, n.sum(), water.sum())
        for many in (3, 10, 30, 100):
            group = near(points, rng.choice(len(n), min(400, len(n)), replace=False), min(many, len(n)))
            against(n[group].sum(1), water[group].sum(1), n.sum(), water.sum())
    for country in ("ES", "SE", "CA", "MY", "CT"):
        around = places.pick("Catalonia", "Spain") if country == "CT" else places.pick(country=country)
        q = t[(t.parent == around) & (t.level == places.REGION) & (t.litres > 0) & (t.people > 0)]
        n, water = q.people.to_numpy(), (q.people * q.litres).to_numpy()
        area.append(pd.DataFrame({"country": country, "people": n, "off": np.log(water / n / ((water.sum() - water) / (n.sum() - n)))}))
    on_map = pd.concat(on_map, ignore_index=True)
    return pd.concat(area, ignore_index=True), on_map


def old_counts() -> dict:
    """The official counts of the towns in several years. Each country has a function that takes the year."""
    french = pd.read_excel(sources.file("fr_people"), sheet_name=0, header=5, dtype=str).set_index("CODGEO")
    def france(year):
        column = f"PMUN{year}" if year >= 2006 else next(c for c in french if c[:4] in ("PSDC", "PTOT") and c.endswith(str(year)[2:]) and len(c) <= 8)
        return number(french[column])
    us = pd.read_csv(sources.file("us_people"), encoding="latin1", dtype={"STATE": str, "COUNTY": str})
    us.index = us.STATE + us.COUNTY
    italian = {2019: "it_people19", 2026: "it_people"}
    return {"IT": lambda y: number(italy_people(italian[y])["Totale"]), "US": lambda y: us[f"POPESTIMATE{y}"].astype(float), "FR": france}


def moved_towns(counts: dict, country: str, a: int, b: int) -> pd.DataFrame:
    """Each town with its count of year a, moved to year b by the library, and its real count of year b."""
    t = places.table()
    ids = t.index[(t.country == country) & (t.level == places.TOWN)]
    old, new = (counts[country](y).reindex(t.code[ids]).to_numpy() for y in (a, b))
    ok = (old > 0) & (new > 0)
    ids = ids[ok]
    fake = t.assign(people=np.nan, people_year=np.nan)
    fake.loc[ids, ["people", "people_year"]] = np.c_[old[ok], np.full(len(ids), a)]
    return pd.DataFrame({"parent": t.parent[ids], "old": old[ok], "now": counting.moved(fake, *counting._maps(), b)[ids], "new": new[ok]}, ids)


def moved() -> pd.DataFrame:
    """Old and newer counts of the same towns, the first moved to the year of the second by the library."""
    counts = old_counts()
    pairs = [("IT", 2019, 2026), ("IT", 2026, 2019), ("US", 2021, 2025), ("US", 2025, 2021), ("US", 2023, 2025)]
    pairs += [("FR", 2025, y) for y in (2023, 2020, 2015, 2010, 2006, 1999, 1990, 1982, 1975)] + [("FR", y, 2025) for y in (2015, 2006)]
    out = []
    for country, a, b in pairs:
        d = moved_towns(counts, country, a, b)
        for group in (np.arange(len(d)), d.parent.to_numpy(), np.zeros(len(d))):
            g = d[["now", "new"]].groupby(group).sum()
            out.append(pd.DataFrame({"country": country, "years": abs(b - a), "people": g.new, "off": np.log(g.new / g.now)}))
    return pd.concat(out, ignore_index=True)


def quantiles(d: pd.DataFrame, shares: list[float], values: pd.Series) -> list[float]:
    """Quantiles in which each country counts the same. A handful of places can't speak for a country."""
    many = d.groupby("country").off.transform("size") >= ENOUGH
    if d.country[many].nunique() > 1:
        d, values = d[many], values[many]
    weight = 1 / d.groupby("country").off.transform("size")
    order = np.argsort(values.to_numpy())
    level = np.cumsum(weight.to_numpy()[order]) / weight.sum()
    return [float(values.to_numpy()[order][min(np.searchsorted(level, s), len(order) - 1)]) for s in shares]


def with_years(d: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """The width after one year by size, and the power of the years: width = first x years ** power."""
    d = d.assign(size=pd.cut(d.people, EDGES, labels=PEOPLE).astype(float), wide=d.off.abs())
    g = d.groupby(["country", "size", "years"]).wide.agg(["size", lambda s: s.quantile(0.9)]).set_axis(["n", "wide"], axis=1).reset_index()
    g = g[(g.n >= ENOUGH) & (g.wide > 0)]
    x, y = np.log(g.years), np.log(g.wide)
    by = [g.country, g["size"]]
    dx, dy = x - x.groupby(by).transform("mean"), y - y.groupby(by).transform("mean")
    power = round(float((dx * dy).sum() / (dx ** 2).sum()), 2)
    # Whole countries and big regions are few, so all their changes count, not only classes with 20 places.
    first = {}
    for size, q in d.groupby("size"):
        q = q.assign(one=q.wide / q.years ** power)
        first[size] = quantiles(q, [0.9], q.one)[0]
    return pd.DataFrame({"people": list(first), "low": list(first.values()), "high": list(first.values())}), power


def by_size(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for size, q in d.groupby(pd.cut(d.people, EDGES, labels=PEOPLE).astype(float)):
        low, high = quantiles(q, [0.05, 0.95], q.off)
        rows.append((size, max(-low, 0), max(high, 0)))
    return pd.DataFrame(rows, columns=["people", "low", "high"])


def tables(samples: dict, without: str | None = None) -> pd.DataFrame:
    out = []
    for name, d in samples.items():
        d = d[d.country != without]
        t, power = with_years(d) if "years" in d else (by_size(d), 0.0)
        t[["low", "high"]] = t[["low", "high"]].cummin()  # more people, never a wider range
        out.append(t.assign(reason=name, power=power))
    return pd.concat(out, ignore_index=True)[["reason", "people", "low", "high", "power"]].round(3)


def check_one(name: str) -> tuple:
    """The shares of the places of one country that are inside, with the widths of the other countries."""
    t, rng, samples = places.table(), np.random.default_rng(2), pd.read_pickle(KEPT)
    table = tables(samples, without=name)
    ranges._table = lambda: {k: (np.log(r.people.to_numpy()), r.low.to_numpy(), r.high.to_numpy(), r.power.iloc[0]) for k, r in table.groupby("reason")}
    g = gpd.read_parquet(ROOT / f"build/borders/{name}.parquet").drop_duplicates("code").set_index("code")
    q = t[(t.country == TOWNS[name]) & (t.level == places.TOWN) & (t.step == "own") & (t.people > 0) & t.code.isin(g.index)]
    others = []
    for reason in ("age", "map", "moved"):
        d = samples[reason]
        d = d[d.country == name]
        d = d.sample(min(len(d), 1000), random_state=1)
        wide = np.array([ranges.width(reason, p, y) for p, y in zip(d.people, d.years if "years" in d else np.ones(len(d)))]).reshape(-1, 2)
        others.append((d.off.to_numpy() >= -wide[:, 0]) & (d.off.to_numpy() <= wide[:, 1]))
    others = [np.mean(x) if len(x) else np.nan for x in others]
    if q.empty:  # Catalonia has no numbers for single towns
        return name, np.nan, np.nan, np.nan, *others
    middle = g.geometry.loc[q.code].centroid
    points, n, water, all_n = np.c_[middle.x, middle.y], q.people.to_numpy(), (q.people * q.litres).to_numpy(), q.people.sum()
    region, all_water = np.unique(q.parent, return_inverse=True)[1], water.sum()
    region_n, region_water = np.bincount(region, n), np.bincount(region, water)

    def inside(true, guess, ids, basis, own, basis_n) -> bool:
        rows = pd.DataFrame({"country": name, "people": n[ids], "weight": guess, "basis": basis, "own": own, "basis_people": basis_n,
                             "litres_years": 1, "counted": True, "count_years": 0, "inside": 1.0})
        low, high = ranges.around(rows)
        return low * np.sum(guess) <= true <= high * np.sum(guess)

    some = rng.choice(len(q), min(400, len(q)), replace=False)
    of_country = [inside(water[i], [n[i] * (all_water - water[i]) / (all_n - n[i])], [i], 1, False, all_n) for i in some]
    of_region = [inside(water[i], [n[i] * (region_water[r] - water[i]) / (region_n[r] - n[i])], [i], 1, False, region_n[r])
                 for i, r in zip(some, region[some]) if region_n[r] > 2 * n[i]]
    mixed = []
    for ids in near(points, some[:200], 20):
        hidden = rng.random(20) < 0.5  # half of the towns have no number of their own
        guess = np.where(hidden, n[ids] * (all_water - water[ids[hidden]].sum()) / (all_n - n[ids[hidden]].sum()), water[ids])
        mixed.append(inside(water[ids].sum(), guess, ids, np.where(hidden, 1, 1000 + ids), ~hidden, np.where(hidden, all_n, n[ids])))
    return name, np.mean(of_country), np.mean(of_region), np.mean(mixed), *others


def check() -> None:
    """Are nine in ten places inside, when their country had no part in the widths?"""
    with ProcessPoolExecutor(6) as pool:
        out = list(pool.map(check_one, TOWNS))
    columns = ["", "number of the country", "number of the region", "20 towns, half without a number", "litres of another year", "people from the map", "count moved"]
    t = pd.DataFrame(out, columns=columns).set_index("")
    t.loc["average"] = t.mean()
    print("Places inside the range in %, each country tested with the widths of the others:")
    print((t * 100).round(0).to_string())


def main() -> None:
    if not KEPT.exists() or "check" not in sys.argv:
        area, on_map = area_and_map()
        pd.to_pickle({"age": age(), "area": area, "map": on_map, "moved": moved()}, KEPT)
    samples = pd.read_pickle(KEPT)
    t = tables(samples)
    if "check" not in sys.argv:
        t.to_csv(ROOT / "src/waterneed/data/ranges.csv", index=False, lineterminator="\n")
    show = t.assign(low=np.exp(-t.low).round(2), high=np.exp(t.high).round(2))
    print(show.pivot(index="people", columns="reason", values=["low", "high"]).to_string())
    if "check" in sys.argv:
        check()
    print("power of the years:", t.groupby("reason").power.first().to_dict(), "| samples:", {k: (len(v), sorted(v.country.unique())) for k, v in samples.items()})


if __name__ == "__main__":
    main()
