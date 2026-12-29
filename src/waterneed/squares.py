"""Which place each square of the 1 km map belongs to: its town, else its region, else its country.

The grid is made by tools/make_squares.py from the official borders. It is cut into the same tiles as
the population map. A tile holds the ids of its places and, for each square, the number of the place in
this list, as the difference to the square on its left, packed with LZMA.
"""

from __future__ import annotations

import lzma
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

import numpy as np

FILE = Path(__file__).parent / "data" / "squares.npz"
TILE = 512


@lru_cache(maxsize=1)
def _grid() -> dict:
    with np.load(FILE) as file:
        grid = {name: file[name] for name in file.files}
    grid["where"] = {(int(x), int(y)): i for i, (x, y) in enumerate(grid["tiles"])}
    return grid


@lru_cache(maxsize=200)
def tile(column: int, row: int) -> np.ndarray:
    """The ids of the places in the squares of one tile. 0 = no place, mostly sea."""
    grid = _grid()
    i = grid["where"].get((column, row))
    if i is None:
        out = np.zeros((TILE, TILE), "int32")
    else:
        ids = grid["ids"][grid["first"][i]:grid["first"][i + 1]]
        packed = grid["data"][grid["start"][i]:grid["start"][i + 1]].tobytes()
        if packed:
            steps = np.frombuffer(lzma.decompress(packed, lzma.FORMAT_ALONE), "<u2").reshape(TILE, TILE)
            out = ids[np.cumsum(steps, axis=1, dtype="uint16")]
        else:
            out = np.full((TILE, TILE), ids[0])
    out.flags.writeable = False
    return out


def window(col: int, row: int, cols: int, rows: int) -> np.ndarray:
    """The ids in ``rows`` x ``cols`` squares of 1 km, from the square (``col``, ``row``)."""
    out = np.zeros((rows, cols), "int32")
    for y in range(row // TILE, (row + rows - 1) // TILE + 1):
        for x in range(col // TILE, (col + cols - 1) // TILE + 1):
            left, top = x * TILE - col, y * TILE - row  # where this tile lies in the window
            c, r = max(left, 0), max(top, 0)
            part = tile(x, y)[r - top:rows - top, c - left:cols - left]
            out[r:r + part.shape[0], c:c + part.shape[1]] = part
    return out


def tiles_with(ids: Iterable[int]) -> list[tuple[int, int]]:
    """The tiles, as (column, row), in which at least one of these places has a square."""
    grid = _grid()
    found = np.flatnonzero(np.isin(grid["ids"], [i for i in ids if i > 0]))
    owners = np.unique(np.searchsorted(grid["first"], found, "right") - 1)
    return [(int(x), int(y)) for x, y in grid["tiles"][owners]]


def forget() -> None:
    _grid.cache_clear()
    tile.cache_clear()


def pack(tiles: dict[tuple[int, int], np.ndarray]) -> dict[str, np.ndarray]:
    """The arrays of the file, from the ids in each tile. Used by tools/make_squares.py."""
    how = [{"id": lzma.FILTER_LZMA1, "preset": 6, "dict_size": 1 << 19}]  # a tile has 512 kB
    keys = sorted(key for key, ids in tiles.items() if ids.any())
    lists, parts = [], []
    for key in keys:
        ids, number = np.unique(tiles[key], return_inverse=True)
        number = number.reshape(TILE, TILE).astype("<u2")
        steps = np.diff(number, axis=1, prepend=np.zeros((TILE, 1), "<u2"))
        lists.append(ids.astype("int32"))
        parts.append(lzma.compress(steps.astype("<u2").tobytes(), lzma.FORMAT_ALONE, filters=how) if len(ids) > 1 else b"")
    return {
        "tiles": np.array(keys, "uint16").reshape(-1, 2),
        "ids": np.concatenate(lists), "first": np.cumsum([0, *map(len, lists)]),
        "data": np.frombuffer(b"".join(parts), "uint8"), "start": np.cumsum([0, *map(len, parts)]),
    }
