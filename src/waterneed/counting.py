"""How many people live in each town of a place or an area.

The official count says how many people a town has. The population map says where in the town they
live, and how their number changes over the years. So the map is matched to the count: if a town has
5% more people in the count than on the map of the same year, each of its squares gets 5% more.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from . import places, population, shapes, squares

SMALL = 500  # km²; for smaller areas the map with squares of 100 m is used
FEW = 20     # people; with fewer on the map, a town can't be matched
TILE = squares.TILE


def on_map(ids: Iterable[int], year: int) -> np.ndarray:
    """The people that the 1 km map shows in the squares of each place, without any match."""
    ids = np.asarray(ids, int)
    total = np.zeros(len(places.table()) + 1)
    for key, people in population.tiles(squares.tiles_with(ids), year):
        total += np.bincount(squares.tile(*key).ravel(), people.ravel(), len(total))
    return total[ids]


def whole(place: int, year: int) -> pd.Series:
    """The people of a place and of each place in it, by id. The map is only loaded where a count is of another year."""
    ids = places.family(place)
    t = places.table().loc[ids]
    single = t.on_map.notna().to_numpy()  # has its own count, not the sum of the towns in it
    ready = single & (t.people_year == year).to_numpy()
    people = np.where(ready, t.people, np.nan)
    todo = ~ready
    if todo.any():
        now = on_map(ids[todo], year)
        then = t.on_map.to_numpy()[todo]
        with np.errstate(invalid="ignore", divide="ignore"):
            moved = t.people.to_numpy()[todo] * np.where(then >= FEW, now / then, 1)
        people[todo] = np.where(single[todo], moved, now)
    return pd.Series(people, ids)


def factors() -> np.ndarray:
    """People by the official count for each person on the map, for all ids. 1 where there's no count."""
    t = places.table()
    with np.errstate(invalid="ignore", divide="ignore"):
        f = np.where(t.on_map >= FEW, t.people / t.on_map, 1.0)
    return np.r_[1.0, f]


def best_size(shape: shapes.Polygons) -> int:
    """The size of the squares for an area: 100 m if it's small, else 1 km."""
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
        for key, people in population.tiles(shares, year, size):
            total[:] += np.bincount(_ids(*key, size).ravel(), (people * shares[key]).ravel(), len(total))
        part.clear()

    for item in shapes.cover(shape, size):
        part.append(item)
        if len(part) == 32:  # a part at a time, so that a continent fits into the memory
            add()
    add()
    total *= factors()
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
