"""Boxes and shapes, and how much of each square of the map they cover."""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from .projection import COLUMNS, NORTH, RADIUS, ROWS, WEST, to_lonlat

TILE = 512
LINES = 10  # lines across each square on which the borders are looked up
_HELP = "Give a GeoJSON shape, a shapely shape, a GeoDataFrame or box=(west, south, east, north)."
Polygons = list[list[np.ndarray]]  # each polygon is a list of rings, each ring has the columns longitude and latitude


def from_box(box) -> dict:
    """The GeoJSON shape of ``(west, south, east, north)`` in degrees. West may be larger than east: across 180 degrees."""
    try:
        if isinstance(box, str) or len(box) != 4:
            raise TypeError
    except TypeError:
        raise ValueError(f"box needs four numbers: (west, south, east, north), not {box!r}.") from None
    try:
        west, south, east, north = (float(x) for x in box)
    except (TypeError, ValueError):
        raise ValueError(f"box needs four numbers: (west, south, east, north), not {box!r}.") from None
    _check_degrees(np.array([[west, south], [east, north]]))
    if south >= north:
        raise ValueError(f"The south edge of the box ({south:g}) has to be below the north edge ({north:g}). The order is (west, south, east, north).")
    if west == east:
        raise ValueError(f"The west and the east edge of the box are the same ({west:g}).")
    if west > east:
        east += 360
    middle = (west + east) / 2
    return {"type": "Polygon", "coordinates": [[(west, south), (middle, south), (east, south), (east, north), (middle, north), (west, north), (west, south)]]}


def polygons(shape) -> Polygons:
    """The polygons of a GeoJSON shape, a shapely shape, or a GeoDataFrame in any coordinate system."""
    if hasattr(shape, "to_crs") and getattr(shape, "crs", None) is not None and not shape.crs.equals(4326):
        shape = shape.to_crs(4326)
    if not hasattr(shape, "__geo_interface__"):
        shape = getattr(shape, "geometry", shape)  # one row of a GeoDataFrame
    shape = getattr(shape, "__geo_interface__", shape)
    if not isinstance(shape, dict) or "type" not in shape:
        raise TypeError(f"This isn't a shape: {str(shape)[:60]!r}. {_HELP}")
    found: Polygons = []
    _collect(shape, found)
    found = [p for p in found if p]
    if not found:
        raise ValueError("This shape is empty.")
    for polygon in found:
        for ring in polygon:
            _check_degrees(ring)
            wide = np.abs(np.diff(ring[:, 0], append=ring[:1, 0]))
            if ((wide > 180) & (np.abs(wide - 360) > 1e-9)).any():
                raise ValueError("One edge of this shape is more than 180 degrees long. If the shape lies across the 180 degree line, "
                                 "use longitudes above 180 (190 instead of -170), or give box=(west, south, east, north).")
    return found


def _collect(shape: dict, found: Polygons) -> None:
    kind = shape.get("type")
    if kind == "FeatureCollection":
        for feature in shape.get("features") or []:
            _collect(feature, found)
    elif kind == "Feature":
        if shape.get("geometry"):
            _collect(shape["geometry"], found)
    elif kind == "GeometryCollection":
        for part in shape.get("geometries") or []:
            _collect(part, found)
    elif kind in ("Polygon", "MultiPolygon"):
        parts = shape.get("coordinates") or []
        for rings in [parts] if kind == "Polygon" else parts:
            found.append([np.array([point[:2] for point in ring], float) for ring in rings if len(ring) > 2])
    elif kind in ("Point", "MultiPoint", "LineString", "MultiLineString", "LinearRing"):
        raise ValueError(f"A {kind} has no area. {_HELP}")
    else:
        raise TypeError(f"This isn't a shape: it has the type {kind!r}. {_HELP}")


def _check_degrees(points: np.ndarray) -> None:
    if not np.isfinite(points).all():
        raise ValueError("Some coordinates aren't numbers.")
    far = (np.abs(points) / [360, 90]).max(axis=1)
    if far.max() > 1:
        text = "Coordinates have to be in degrees: longitudes from -180 to 180, latitudes from -90 to 90."
        if far.max() > 10:
            raise ValueError(f"{text} Yours look like metres. With geopandas, set the coordinate system of the shape (set_crs), and waterneed changes it to degrees.")
        raise ValueError(f"{text} One of yours is ({{:g}}, {{:g}}).".format(*points[far.argmax()]))


def cover(shape: Polygons, size: int = 1000) -> Iterator[tuple[tuple[int, int], np.ndarray]]:
    """For each tile of the map that the shape touches: (column, row) of the tile, and the covered share of its squares.

    A parallel is a straight horizontal line on this map, and x grows evenly along it. So the borders
    are crossed with ten parallels per row of squares, exactly, and the covered part of each square is
    measured along these lines. Where polygons overlap, the ground counts once.
    """
    scale = 1000 // size
    columns, rows = COLUMNS * scale, ROWS * scale
    edges, owner = [], []
    for number, polygon in enumerate(shape):
        for ring in polygon:
            edges.append(np.hstack([ring, np.roll(ring, -1, axis=0)]))
            owner.append(np.full(len(ring), number))
    lon1, lat1, lon2, lat2 = np.vstack(edges).T
    owner = np.concatenate(owner)
    low, high = np.minimum(lat1, lat2), np.maximum(lat1, lat2)

    # The parallels, from north to south. Turned round for the search, because searchsorted needs rising numbers.
    lines = NORTH - (np.arange(rows * LINES) + 0.5) / LINES * size
    parallels = to_lonlat(np.zeros_like(lines), lines)[1][::-1]
    first, last = np.searchsorted(parallels, low, "left"), np.searchsorted(parallels, high, "left")  # these lines cross the edge
    if not (last > first).any():
        return
    top_line, bottom_line = len(lines) - last.max(), len(lines) - 1 - first[last > first].min()
    for band in range(top_line // LINES // TILE, bottom_line // LINES // TILE + 1):
        start, stop = band * TILE * LINES, min((band + 1) * TILE * LINES, len(lines))
        a = np.maximum(first, len(lines) - stop)  # the same lines, counted from the south
        n = np.maximum(np.minimum(last, len(lines) - start) - a, 0)
        edge = np.repeat(np.arange(len(n)), n)
        line = a[edge] + np.arange(len(edge)) - np.repeat(np.cumsum(n) - n, n)
        lat = parallels[line]
        lon = lon1[edge] + (lat - lat1[edge]) / (lat2[edge] - lat1[edge]) * (lon2[edge] - lon1[edge])
        order = np.lexsort((lon, line, owner[edge]))  # along each line of each polygon: in, out, in, out
        lon, line = _together(lon[order], line[order])
        row = (len(lines) - 1 - line) // LINES - band * TILE
        angle = np.arcsin(lines[len(lines) - 1 - line] / (np.sqrt(2) * RADIUS))
        wide = np.sqrt(8) / 180 * RADIUS * np.cos(angle)  # metres per degree on this parallel
        parts = []
        for turn in (0, -360, 360):  # what lies beyond 180 degrees goes on at the other side
            west, east = np.clip(lon[:, 0] + turn, -180, 180), np.clip(lon[:, 1] + turn, -180, 180)
            keep = east > west
            parts.append((row[keep], (west * wide - WEST)[keep] / size, (east * wide - WEST)[keep] / size))
        row, west, east = (np.concatenate(x) for x in zip(*parts))
        if not len(row):
            continue
        left, right = int(west.min()) // TILE, min(int(east.max()), columns - 1) // TILE
        total = np.zeros((TILE, (right - left + 1) * TILE + 2))
        for x, sign in ((west, 1.0), (east, -1.0)):
            x = x - left * TILE
            whole = x.astype(int)
            np.add.at(total, (row, whole), sign * (1 - (x - whole)))
            np.add.at(total, (row, whole + 1), sign * (x - whole))
        total = np.clip(np.cumsum(total, axis=1) / LINES, 0, 1)
        total[total < 1e-9] = 0
        for tile in range(left, right + 1):
            share = total[:, (tile - left) * TILE:(tile - left + 1) * TILE]
            if share.any():
                yield (tile, band), share


def _together(lon: np.ndarray, line: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Joins the stretches of all polygons on each line. ``lon`` holds where they begin and end, by turns."""
    way = np.tile([1, -1], len(lon) // 2)
    order = np.lexsort((-way, lon, line))
    lon, line, way = lon[order], line[order], way[order]
    inside = np.cumsum(way)  # in how many polygons we are, after this border
    begin, end = (way == 1) & (inside == 1), inside == 0
    return np.column_stack([lon[begin], lon[end]]), line[begin]
