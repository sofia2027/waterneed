"""Finds the squares of a place, and puts people into them on the made-up map."""

import numpy as np
from shapely.geometry import box
from store import finer

from waterneed import counting, places, projection, shapes, squares


def squares_of(place):
    """All squares of a place, as a list of (column, row)."""
    out = []
    for x, y in squares.tiles_with([place]):
        rows, cols = np.nonzero(squares.tile(x, y) == place)
        out += [(x * 512 + int(c), y * 512 + int(r)) for r, c in zip(rows, cols)]
    return out


def edges(cells):
    """West, south, east and north of these squares, in degrees."""
    cols, rows = np.array(cells).T
    lon, lat = projection.to_lonlat(projection.WEST + np.array([cols.min(), cols.max() + 1, cols.min(), cols.max() + 1]) * 1000,
                                    projection.NORTH - np.array([rows.min(), rows.min(), rows.max() + 1, rows.max() + 1]) * 1000)
    return lon.min(), lat.min(), lon.max(), lat.max()


def box_around(cells):
    return shapes.polygons(shapes.from_box(edges(cells)))


def settle(store, *names, year=2025):
    """Towns with the people of the real map, each in its own squares and nobody anywhere else. Returns a shape around them."""
    cells, shape = {}, None
    for name, country in names:
        place = places.pick(name, country)
        here = squares_of(place)
        cells.update(dict.fromkeys(here, counting.on_map(year)[place] / len(here)))
        around = box(*edges(here))
        shape = around if shape is None else shape.union(around)
    size = counting.best_size(shapes.polygons(shape))
    store.put(year, finer(cells) if size == 100 else cells, size)
    return shape
