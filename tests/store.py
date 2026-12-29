"""A small made-up store on this computer. It has the layout and the answers of the real one, with other numbers."""

import struct
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

TILE = 512
SIZES = {1000: (36_082, 18_000), 100: (360_820, 180_000)}


def tiff(cells: dict, size: int) -> bytes:
    """The file of one map. ``cells`` is {(column, row): people}; all other squares are sea or have no tile."""
    width, height = SIZES[size]
    across, down = -(-width // TILE), -(-height // TILE)
    where, people = np.array(list(cells), "int64").reshape(-1, 2), np.array(list(cells.values()), float)
    tiles, keys = {}, where[:, 1] // TILE * across + where[:, 0] // TILE
    order = np.argsort(keys, kind="stable")
    for rows in np.split(order, np.flatnonzero(np.diff(keys[order])) + 1):
        if len(rows):
            tile = tiles[int(keys[rows[0]])] = np.full((TILE, TILE), -200.0)
            tile[where[rows, 1] % TILE, where[rows, 0] % TILE] = people[rows]
    big = size == 100  # the real 100 m files are BigTIFF, the others aren't
    count, offset = ("<Q", "<Q") if big else ("<H", "<I")
    codes = {2: "s", 3: "H", 4: "I", 12: "d", 16: "Q"}
    n = across * down
    entries = [(256, 4, [width]), (257, 4, [height]), (258, 3, [64]), (259, 3, [8]), (262, 3, [1]), (277, 3, [1]), (284, 3, [1]), (317, 3, [1]),
               (322, 3, [TILE]), (323, 3, [TILE]), (324, 16 if big else 4, None), (325, 4, None), (339, 3, [3]),
               (33550, 12, [float(size), float(size), 0.0]), (33922, 12, [0.0, 0.0, 0.0, -18_041_000.0, 9_000_000.0, 0.0]), (42113, 2, b"-200\0")]
    start, room, step = (16, 8, 20) if big else (8, 4, 12)
    after = start + struct.calcsize(count) + step * len(entries) + room  # the lists follow the directory
    lists, position = {}, after
    for tag, kind, value in entries:
        length = n if value is None else len(value)
        bytes_ = length * struct.calcsize("<" + codes[kind])
        if bytes_ > room:
            lists[tag] = position
            position += bytes_
    offsets, sizes, body = np.zeros(n, "<u8" if big else "<u4"), np.zeros(n, "<u4"), b""
    for key, tile in sorted(tiles.items()):
        packed = zlib.compress(tile.astype("<f8").tobytes())
        offsets[key], sizes[key] = position + len(body), len(packed)
        body += packed
    out = bytearray(b"II+\0\x08\0\0\0" + struct.pack("<Q", start) if big else b"II*\0" + struct.pack("<I", start))
    out += struct.pack(count, len(entries))
    tail = b""
    for tag, kind, value in entries:
        data = offsets.tobytes() if tag == 324 else sizes.tobytes() if tag == 325 else value if kind == 2 else struct.pack(f"<{len(value)}{codes[kind]}", *value)
        length = n if value is None else len(value)
        out += struct.pack("<HH", tag, kind) + struct.pack(offset, length)
        out += struct.pack(offset, lists[tag]) if tag in lists else data.ljust(room, b"\0")
        tail += data if tag in lists else b""
    return bytes(out + struct.pack(offset, 0) + tail + body)


def finer(cells: dict) -> dict:
    """The squares of 100 m in these squares of 1 km, with the same people."""
    return {(c * 10 + i, r * 10 + j): people / 100 for (c, r), people in cells.items() for i in range(10) for j in range(10)}


class Store:
    """A web server with the files. ``trouble`` makes it fail in one of the ways that real servers do."""

    def __init__(self):
        self.files, self.asked, self.sent, self.trouble, self.healthy_after = {}, 0, 0, None, 10**9
        store = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                store.asked += 1
                body = store.files.get(self.path)
                trouble = store.trouble if store.asked <= store.healthy_after else None
                if trouble == "busy" or body is None:
                    self.send_response(503 if trouble else 404)
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                if trouble == "hangs up":
                    return self.connection.close()
                first, last = (int(x) for x in self.headers["Range"].removeprefix("bytes=").split("-"))
                last = min(last, len(body) - 1)
                if trouble == "whole file":
                    self.send_response(200)
                    self.send_header("Content-Length", str(10**10))
                    self.end_headers()
                    return self.wfile.write(body[:1000])
                part = body[first:last + 1]
                if trouble == "garbage" and first > 0:
                    part = bytes(len(part))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{len(body)}")
                self.send_header("Content-Length", str(len(part)))
                self.end_headers()
                if trouble == "half an answer":
                    self.wfile.write(part[:len(part) // 2])
                    return self.connection.close()
                store.sent += len(part)
                self.wfile.write(part)

            def log_message(self, *args):
                pass

            def handle_one_request(self):
                try:
                    super().handle_one_request()
                except (ConnectionError, ValueError):
                    self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    def put(self, year: int, cells: dict, size: int = 1000) -> None:
        name = f"GHS_POP_E{year}_GLOBE_R2023A_54009_{size}_V1_0.tif"
        self.files[f"/{size}m/{year}/{name}"] = tiff(cells, size)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
