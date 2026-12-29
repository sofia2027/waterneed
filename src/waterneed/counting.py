"""How many people live in each town of a place or an area, in any year from 1975 to 2030.

The official count says how many people a town has. The population map says where in the town they
live, and how their number changes over the years. The two are matched:

* If a town has 5% more people in the count than on the map, each of its squares gets 5% more.
* A count moves to another year with the change on the map: the change of the town's region, and one
  third of what the town itself does differently. In tests with old counts from Italy, France and the
  USA this was better than the change of the town alone, and better than an old count left as it is.

The people that the map shows in each place are in the library, for all maps. So only boxes and shapes
have to read the map itself.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import places, population, shapes, squares

FILE = Path(__file__).parent / "data" / "on_map.npz"
OWN = 1 / 3  # the part of a town's own difference from its region that counts
FEW = 20     # people; with fewer on the map, a town can't be matched
SMALL = 50_000  # km²; for smaller areas the map with squares of 100 m is used
TILE = squares.TILE


@lru_cache(maxsize=1)
def _maps() -> tuple[np.ndarray, np.ndarray]:
    """The people that each map shows in the squares of each place, and the years of the maps. Made by tools/match_people.py."""
    with np.load(FILE) as file:
        return unpack(file["packed"]), file["years"]


def pack(maps: np.ndarray) -> np.ndarray:
    """Numbers of people with an accuracy of 0.05%: logarithms, as the difference to the map before."""
    return np.diff(np.round(np.log1p(maps) * 1000).astype("int32"), axis=1, prepend=0).astype("int16").T


def unpack(packed: np.ndarray) -> np.ndarray:
    return np.expm1(np.cumsum(packed.T, axis=1, dtype="int32") / 1000)


def _at(maps: np.ndarray, years: np.ndarray, year: float) -> np.ndarray:
    """One column for any year, on a straight line between two maps."""
    i = int(np.clip(np.searchsorted(years, year, "right") - 1, 0, len(years) - 2))
    share = (year - years[i]) / (years[i + 1] - years[i])
    return maps[:, i] * (1 - share) + maps[:, i + 1] * share


def on_map(year: int) -> np.ndarray:
    """The people on the map in the squares of each place. Position = id, 0 = people in no place."""
    return _at(*_maps(), year)


def moved(table: pd.DataFrame, maps: np.ndarray, years: np.ndarray, year: int) -> np.ndarray:
    """The people of each place in ``year``, without the places in it. Without an official count: the people on the map."""
    parent = np.r_[0, table.parent]
    town = np.r_[-1, table.level] == places.TOWN
    count, counted = np.r_[np.nan, table.people.astype(float)], np.r_[np.nan, table.people_year.astype(float)]
    count[parent] = np.nan  # the count of a region or country is the sum of its towns
    region = np.where(town, parent, np.arange(len(parent)))
    now = _at(maps, years, year)
    all_now = np.bincount(region, now, len(now))[region]
    out = now.copy()
    for then in np.unique(counted[~np.isnan(count)]):
        rows = np.flatnonzero((counted == then) & ~np.isnan(count))
        if then == year:
            out[rows] = count[rows]
            continue
        before = _at(maps, years, then)
        all_before = np.bincount(region, before, len(before))[region]
        with np.errstate(divide="ignore", invalid="ignore"):
            wide = np.where((all_before >= FEW) & (all_now >= FEW), all_now / all_before, 1)
            own = np.where((before >= FEW) & (now >= FEW), now / before, wide)
        out[rows] = (count * np.where(town, wide ** (1 - OWN) * own ** OWN, own))[rows]
    return out


@lru_cache(maxsize=16)
def people(year: int) -> np.ndarray:
    """The people of each place in one year, without the places in it. Position = id, 0 = people in no place."""
    out = moved(places.table(), *_maps(), year)
    out.flags.writeable = False
    return out


@lru_cache(maxsize=1)
def counted() -> np.ndarray:
    """Which places have an official count of their own. The count of a region or country with towns is only their sum."""
    t = places.table()
    own = np.r_[False, t.people.notna()]
    own[np.r_[0, t.parent]] = False
    return own


def whole(place: int, year: int) -> pd.Series:
    """The people of a place and of each place in it, by id."""
    ids = places.family(place)
    return pd.Series(people(year)[ids], ids)


def best_size(shape: shapes.Polygons) -> int:
    """The size of the squares for an area: 100 m, or 1 km if it's very large.

    At the coast a square of 1 km is partly water, and all its people live on the rest. An area that ends at
    the shoreline would lose some of them: 4% in Calabria. With squares of 100 m it is 0.4%.
    """
    km2 = 0.0
    for _, share in shapes.cover(shape, 1000):
        km2 += share.sum()
        if km2 > SMALL:
            return 1000
    return 100


def area(shape: shapes.Polygons, year: int, size: int | None = None) -> pd.Series:
    """The people of each town in an area, by id. 0 is the id of squares that belong to no country."""
    size = size or best_size(shape)
    total = np.zeros(len(places.table()) + 1)
    part: list = []

    def add() -> None:
        shares = dict(part)
        for key, here in population.tiles(shares, year, size):
            total[:] += np.bincount(_ids(*key, size).ravel(), (here * shares[key]).ravel(), len(total))
        part.clear()

    for item in shapes.cover(shape, size):
        part.append(item)
        if len(part) == 32:  # a part at a time, so that a continent fits into the memory
            add()
    add()
    seen = on_map(year)
    with np.errstate(divide="ignore", invalid="ignore"):
        total *= np.where(seen >= FEW, people(year) / seen, 1)
    found = np.flatnonzero(total > 0)
    return pd.Series(total[found], found)


def _ids(column: int, row: int, size: int) -> np.ndarray:
    """The place of each square in a tile. The squares of 100 m take the place of their square of 1 km."""
    if size == 1000:
        return squares.tile(column, row)
    many = 1000 // size
    cols, rows = ((np.arange(TILE) + n * TILE) // many for n in (column, row))
    wide = squares.window(cols[0], rows[0], cols[-1] - cols[0] + 1, rows[-1] - rows[0] + 1)
    return wide[np.ix_(rows - rows[0], cols - cols[0])]
