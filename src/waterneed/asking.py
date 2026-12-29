"""The functions that people use: ask for the water, the people or the litres of a place."""

from __future__ import annotations

import numbers

import pandas as pd

from . import counting, origins, places, population, shapes
from .answer import WORDS, Need, rows, whose

YEAR = 2025


def need(place=None, country: str | None = None, *, box=None, region: str | None = None, code: str | None = None,
         year: int = YEAR, litres: float | None = None) -> Need:
    """How much water do the people of a place need?

    place, country     a town, a region or a country by name: need("Zakopane", country="Poland")
    region, code       to choose between places with the same name
    box                any area: (west, south, east, north) in degrees
    place              or a shape: GeoJSON, a shapely shape or a GeoDataFrame, such as a river basin
    year               1975 to 2030
    litres             your own litres per person per day, instead of the official ones
    """
    litres = _check_litres(litres)
    people, inside, label, again, notes = _count(place, country, box, region, code, year)
    return Need(label, int(year), rows(people, inside, int(year), litres), litres, again, notes)


def people(place=None, country: str | None = None, *, box=None, region: str | None = None, code: str | None = None, year: int = YEAR) -> int:
    """How many people live there? It takes the same places as ``need``."""
    return int(_count(place, country, box, region, code, year)[0].round().sum())


def per_person(country: str | None = None, region: str | None = None) -> pd.DataFrame:
    """The litres per person per day of every town in a country, or in all countries.

    ``litres`` is the official number, ``used`` the one that waterneed takes: the town's own number, or the one of its
    region if there is none or if it is doubtful (below 20 or above 1,000).
    """
    t = places.table()
    top = places.pick(region, country, first=places.REGION) if region is not None else places.pick(country=country) if country is not None else None
    d = t if top is None else t.loc[places.family(top)]
    d = d[~d.index.isin(t.parent)]  # a region with towns is only their average
    of = t.reindex(d.basis)
    around = t.name.reindex(d.parent).to_numpy()
    return pd.DataFrame({
        "code": d.code.to_numpy(), "name": d.name.to_numpy(), "kind": d.kind.to_numpy(), "region": pd.Series(around).where((d.level == places.TOWN).to_numpy()),
        "country": d.country.map({c: places.country_name(c) for c in d.country.unique()}).to_numpy(), "litres": d.litres.to_numpy(), "used": d.used.to_numpy(),
        "litres_from": whose(d.basis), "year": of.year.astype("Int64").to_numpy(),
        "counts": of.what.map(WORDS).to_numpy(), "people": d.people.astype("Int64").to_numpy(), "count_year": d.people_year.astype("Int64").to_numpy(),
        "source": of.source.map(origins.table().set_index("key").organisation).to_numpy(),
    })


def find(name: str, country: str | None = None, region: str | None = None) -> pd.DataFrame:
    """All places with this name, with a longer one or with a similar one, and the code of each."""
    return places.find(name, country, region)


def sources() -> pd.DataFrame:
    """Where every number comes from: who publishes it, its year, its address and its terms of use."""
    return origins.table().copy()


def _check_litres(litres) -> float | None:
    if litres is None:
        return None
    if not isinstance(litres, numbers.Real) or isinstance(litres, bool) or not 0 < litres < float("inf"):
        raise ValueError(f"litres has to be a number above 0, such as 120, not {litres!r}.")
    if litres < 1:
        raise ValueError(f"litres is the water of one person on one day, such as 120. {litres:g} looks like m³.")
    return float(litres)


def _count(place, country, box, region, code, year):
    """The people of each town in a place or an area, and what the answer has to know about the question."""
    year = population.check_year(year)
    given = [x for x in (place, box, code) if x is not None]
    if len(given) > 1:
        raise ValueError("Please choose the place in one way: by name, by code, with a box or with a shape.")
    if box is not None or (place is not None and not isinstance(place, str)):
        if country is not None or region is not None:
            raise ValueError("A box or a shape says where the area is, so country and region aren't needed.")
        return _area(place, box, year)
    found = places.pick(place, country, region=region, code=code)
    where = places.table().loc[found]
    label = places.label(found)
    if where.level == places.COUNTRY:
        again = f'country="{where["name"]}"'
    else:
        again = f'code="{where.code}", country="{places.country_name(where.country)}"'
    return counting.whole(found, year), 1.0, label, again, _same_name(found) if place is not None else ()


def _area(shape, box, year: int):
    if box is not None:
        shape = shapes.from_box(box)
        label = "Your box ({:g}, {:g}, {:g}, {:g})".format(*box)
        again = "box=({:g}, {:g}, {:g}, {:g})".format(*box)
    else:
        label, again = "Your area", "shape"
    found = counting.area(shapes.polygons(shape), year)
    everybody = pd.Series(counting.people(year)[found.index], found.index)
    inside = (found / everybody).clip(upper=1).where((everybody > 0) & (found.index > 0), 1.0)
    return found, inside, label, again, ()


def _same_name(place: int) -> tuple:
    """A note about a region with the same name as the town that was found."""
    t = places.table()
    row = t.loc[place]
    if row.level != places.TOWN:
        return ()
    others = t[(t.country == row.country) & (t.level == places.REGION) & (t.name == row["name"]) & (t.people != row.people)]
    return tuple(f'There\'s also the {r.kind} of {r.name_}, with {r.people:,.0f} people: need(code="{r.code}", country="{places.country_name(r.country)}")'
                 for r in others.rename(columns={"name": "name_"}).itertuples() if r.people == r.people)
