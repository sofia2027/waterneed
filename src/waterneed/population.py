"""Reads small parts of the population map from its public store.

The map is GHS-POP R2023A of the Global Human Settlement Layer (European Commission, Joint Research
Centre): people per square of 1 km or 100 m, every five years from 1975 to 2030. The files are large
(284 MB and 5.7 GB). They are cut into tiles of 512 x 512 squares, and only the tiles that are needed
are loaded. The store asks for no account and no key.
"""

from __future__ import annotations

import numbers
import re
import ssl
import struct
import time
import zlib
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
import requests
import truststore
from requests.adapters import HTTPAdapter

STORE = "https://jrc-ghsl.s3.amazonaws.com/ghs-pop/r2023a/54009"
FIRST, LAST, STEP = 1975, 2030, 5
TILE = 512  # squares along each side of a tile
TRIES, WAIT = 3, 1.5  # seconds, longer after each try
HELPERS = 8  # this many parts are loaded at the same time; more made no difference in tests
_KINDS = {1: "B", 2: "s", 3: "H", 4: "I", 12: "d", 16: "Q"}
_WIDTH, _HEIGHT, _BITS, _PACKED, _CHANGE, _OFFSETS, _SIZES, _FORMAT, _NODATA = 256, 257, 258, 259, 317, 324, 325, 339, 42113


class MapError(RuntimeError):
    """The population map can't be read."""


class _Trouble(Exception):
    """An answer that isn't what was asked for. Asking again can help."""


class _SystemTrustAdapter(HTTPAdapter):
    """Checks certificates with the list of this computer, which company networks often need."""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        return super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, proxy, **kwargs):
        kwargs["ssl_context"] = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        return super().proxy_manager_for(proxy, **kwargs)


@lru_cache(maxsize=1)
def _web() -> requests.Session:
    session = requests.Session()
    session.mount("https://", _SystemTrustAdapter(pool_maxsize=HELPERS))
    return session


def _ask(url: str, first: int, count: int) -> bytes:
    """``count`` bytes of a file, fewer only at its end."""
    wanted = {"Range": f"bytes={first}-{first + count - 1}", "Accept-Encoding": "identity"}
    with _web().get(url, headers=wanted, timeout=(15, 60), stream=True) as answer:
        if answer.status_code != 206:  # 200 would be the whole file, up to 5.7 GB
            raise _Trouble(f"it answered with the code {answer.status_code}")
        place = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", answer.headers.get("Content-Range", ""))
        if not place or int(place[1]) != first or int(place[2]) != min(first + count, int(place[3])) - 1:
            raise _Trouble("it sent another part of the file")
        body = answer.content
        if len(body) != int(place[2]) - first + 1:
            raise _Trouble("its answer was cut off")
        return body


def _patiently(what):
    """The result of ``what()``. After trouble it is tried again, three times in all."""
    for left in reversed(range(TRIES)):
        try:
            return what()
        except (requests.RequestException, _Trouble, zlib.error, struct.error) as problem:
            if left:
                time.sleep(WAIT * (TRIES - left))
                continue
            server = STORE.split("//")[-1].split("/")[0]
            if isinstance(problem, (requests.ConnectionError, requests.Timeout)):
                raise MapError(f"The population map can't be reached at {server}. Is this computer online, "
                               "and does your network allow this address?") from problem
            raise MapError(f"The population map can't be read from {server}: {problem or type(problem).__name__}. Please try again later.") from problem


class _File:
    """One GeoTIFF file in the store."""

    def __init__(self, size: int, year: int):
        self.url = f"{STORE}/{size}m/{year}/GHS_POP_E{year}_GLOBE_R2023A_54009_{size}_V1_0.tif"
        self.lists = {}
        _patiently(self._open)

    def _open(self) -> None:
        self.head = _ask(self.url, 0, 65_536)
        big = self.head[:4] == b"II+\0"
        if not big and self.head[:4] != b"II*\0":
            raise _Trouble("this isn't a map file")
        start, count, entry, room = ("<Q", "<Q", "<HHQ", 8) if big else ("<I", "<H", "<HHI", 4)
        at = struct.unpack_from(start, self.head, 8 if big else 4)[0]
        self.tags = {}
        for i in range(struct.unpack_from(count, self.head, at)[0]):
            place = at + struct.calcsize(count) + i * (struct.calcsize(entry) + room)
            tag, kind, length = struct.unpack_from(entry, self.head, place)
            if kind not in _KINDS:
                continue
            place += struct.calcsize(entry)
            if length * struct.calcsize("<" + _KINDS[kind]) > room:
                place = struct.unpack_from(start, self.head, place)[0]
            self.tags[tag] = (_KINDS[kind], place, length)
        layout = [self._one(t) for t in (_PACKED, _CHANGE, _BITS, _FORMAT, 322, 323)]
        if layout != [8, 1, 64, 3, TILE, TILE]:
            raise MapError("The files of the population map have a new layout. Please update waterneed.")
        text = self._one(_NODATA)
        self.sea = float(text.strip(b"\0 "))
        self.across, self.down = -(-self._one(_WIDTH) // TILE), -(-self._one(_HEIGHT) // TILE)

    def _one(self, tag: int):
        kind, place, length = self.tags.get(tag, ("H", None, 0))
        if place is None:
            return None
        return struct.unpack_from(f"<{length}s" if kind == "s" else "<" + kind, self.head, place)[0]

    def look_up(self, rows: Iterable[int]) -> None:
        """Loads the lists that say where the tiles of these rows are and how long they are, for all rows at once."""
        new = [row for row in rows if 0 <= row < self.down and row not in self.lists]
        if new:
            first, many = min(new), max(new) - min(new) + 1
            offsets, sizes = _patiently(lambda: [self._list(tag, first, many) for tag in (_OFFSETS, _SIZES)])
            for i in range(many):
                here = slice(i * self.across, (i + 1) * self.across)
                self.lists[first + i] = offsets[here], sizes[here]

    def _list(self, tag: int, row: int, many: int) -> tuple:
        kind, place, _ = self.tags[tag]
        width = struct.calcsize("<" + kind)
        first, count = place + row * self.across * width, many * self.across * width
        part = self.head[first:first + count] if first + count <= len(self.head) else _ask(self.url, first, count)
        return struct.unpack(f"<{many * self.across}{kind}", part)

    @lru_cache(maxsize=300)  # noqa: B019  the few files stay in memory anyway, see _file
    def packed(self, column: int, row: int) -> bytes:
        """A tile as it lies in the store, checked. Empty when it has only sea."""
        place, length = (list_[column] for list_ in self.lists[row])
        if length == 0:
            return b""

        def load() -> bytes:
            body = _ask(self.url, place, length)
            if len(zlib.decompress(body)) != TILE * TILE * 8:
                raise _Trouble("a part of the map is broken")
            return body
        return _patiently(load)

    def tile(self, column: int, row: int) -> np.ndarray | None:
        if not (0 <= column < self.across and 0 <= row < self.down):
            return None
        body = self.packed(column, row)
        if not body:
            return None
        people = np.frombuffer(zlib.decompress(body), "<f8").reshape(TILE, TILE)
        return np.where(people > 0, people, 0.0)  # the sea is -200


_file = lru_cache(maxsize=24)(_File)


def forget() -> None:
    """Drop everything that was loaded."""
    _file.cache_clear()
    _File.packed.cache_clear()


def check_year(year) -> int:
    whole = isinstance(year, numbers.Real) and not isinstance(year, bool) and float(year).is_integer()
    if not whole or not FIRST <= year <= LAST:
        raise ValueError(f"year has to be a whole number from {FIRST} to {LAST}, the years of the population map, not {year!r}.")
    return int(year)


def tiles(keys: Iterable[tuple[int, int]], year: int = 2025, size: int = 1000) -> Iterator[tuple[tuple[int, int], np.ndarray]]:
    """The people in the squares of several tiles, as pairs of (column, row) of the tile and its numbers.

    Between two maps, the number of people is taken from a straight line.
    """
    year = check_year(year)
    before = min(year // STEP * STEP, LAST)
    share = (year - before) / STEP
    maps = [(before, 1 - share)] + ([(before + STEP, share)] if share else [])

    def one(key: tuple[int, int]) -> np.ndarray:
        people = np.zeros((TILE, TILE))
        for step, weight in maps:
            tile = _file(size, step).tile(*key)
            if tile is not None:
                people += weight * tile
        return people

    keys = list(keys)
    with ThreadPoolExecutor(HELPERS) as helpers:
        for start in range(0, len(keys), 64):  # in parts, so that a large country doesn't fill the memory
            part = keys[start:start + 64]
            for step, _ in maps:
                _file(size, step).look_up({row for _, row in part})  # once, before the helpers start
            yield from zip(part, helpers.map(one, part))


def people_in(col: int, row: int, cols: int, rows: int, year: int = 2025, size: int = 1000) -> np.ndarray:
    """The people in a window of the map: ``rows`` x ``cols`` squares from the square (``col``, ``row``)."""
    out = np.zeros((rows, cols))
    keys = [(x, y) for y in range(row // TILE, (row + rows - 1) // TILE + 1) for x in range(col // TILE, (col + cols - 1) // TILE + 1)]
    for (x, y), people in tiles(keys, year, size):
        left, top = x * TILE - col, y * TILE - row  # where this tile lies in the window
        c, r = max(left, 0), max(top, 0)
        part = people[r - top:rows - top, c - left:cols - left]
        out[r:r + part.shape[0], c:c + part.shape[1]] = part
    return out
