"""The grid of places: which town, region or country each square of the 1 km population map belongs to.

python tools/make_squares.py   ->   src/waterneed/data/squares.npz     (first run borders.py and make_places.py)
"""

import sys
import time
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from sources import ROOT

sys.path.insert(0, str(ROOT / "src"))
from waterneed import squares  # noqa: E402
from waterneed.projection import COLUMNS, NORTH, ROWS, WEST  # noqa: E402

MAP, SIZE, TILE = "ESRI:54009", 1000, squares.TILE
FINE = 4      # squares of 250 m vote for the owner of a square of 1 km
COAST = 8     # squares; the map has people a little beyond the coast line of the borders


def layers(places: pd.DataFrame) -> gpd.GeoDataFrame:
    """All shapes, in the order in which they are drawn: countries, regions, towns."""
    from make_places import REGIONS, TOWNS, world, world_regions
    ids = places.set_index(["country", "code"]).id
    a = world()
    a["id"] = [ids[c, c] for c in a.code]
    a["soft"] = a.code.isin([*TOWNS, *REGIONS])  # has better borders below; these only fill what is left
    b = world_regions()
    b = b[b.code != "ES-CT"]
    b["id"] = [ids[c, r] for c, r in zip(b.iso_a2, b.code)]
    out = [g.assign(geometry=g.geometry.segmentize(0.1)).to_crs(MAP) for g in (a, b)]  # borders bend on this projection
    for country, (table, *_) in TOWNS.items():
        g = gpd.read_parquet(ROOT / f"build/borders/{table}.parquet")
        g["id"] = g.code.map(ids[country])
        out.append(g[g.id.notna()])
    g = pd.concat([x.assign(soft=x.get("soft", False), town=i > 1)[["id", "soft", "town", "geometry"]] for i, x in enumerate(out)], ignore_index=True)
    g["id"], g["soft"] = g.id.astype("int32"), g.soft.fillna(False).astype(bool)
    return g[g.geometry.notna() & ~g.geometry.is_empty].reset_index(drop=True)


def draw(shapes, ids, col: int, row: int, cols: int, rows: int, fine: int) -> np.ndarray:
    grid = from_origin(WEST + col * SIZE, NORTH - row * SIZE, SIZE / fine, SIZE / fine)
    if not len(shapes):
        return np.zeros((rows * fine, cols * fine), "int32")
    return rasterize(zip(shapes, ids), (rows * fine, cols * fine), transform=grid, dtype="int32")


def vote(a: np.ndarray, fine: int) -> np.ndarray:
    """The owner of most small squares in each square. Sea doesn't vote."""
    if fine == 1:
        return a
    rows, cols = a.shape[0] // fine, a.shape[1] // fine
    q = np.sort(a.reshape(rows, fine, cols, fine).swapaxes(1, 2).reshape(rows, cols, fine * fine), axis=2)
    best, most, run = np.zeros((rows, cols), "int32"), np.zeros((rows, cols), "int16"), np.ones((rows, cols), "int16")
    for i in range(fine * fine):
        if i:
            run = np.where(q[:, :, i] == q[:, :, i - 1], run + 1, 1)
        better = (q[:, :, i] > 0) & (run > most)
        best[better], most[better] = q[:, :, i][better], run[better]
    return best


def grow(a: np.ndarray, steps: int) -> np.ndarray:
    """Empty squares get the place next to them, one ring of squares per step."""
    for _ in range(steps):
        empty = a == 0
        if not empty.any() or empty.all():
            break
        wide = np.pad(a, 1)
        new = a.copy()
        for down, right in ((0, 1), (2, 1), (1, 0), (1, 2), (0, 0), (0, 2), (2, 0), (2, 2)):
            near = wide[down:down + a.shape[0], right:right + a.shape[1]]
            new = np.where((new == 0) & empty, near, new)
        a = new
    return a


def one_tile(job) -> tuple[tuple[int, int], np.ndarray]:
    key, shapes, ids, soft, town = job
    shapes = shapely.from_wkb(shapes)
    col, row, side = key[0] * TILE - COAST, key[1] * TILE - COAST, TILE + 2 * COAST
    fine = FINE if town.any() else 1
    hard = vote(draw(shapes[~soft], ids[~soft], col, row, side, side, fine), fine)
    rest = vote(draw(shapes[soft], ids[soft], col, row, side, side, fine), fine) if soft.any() else np.zeros_like(hard)
    a = grow(hard, COAST)
    a = np.where(a == 0, grow(rest, COAST), a)
    return key, a[COAST:-COAST, COAST:-COAST]


def rescue(tiles: dict, g: gpd.GeoDataFrame, places: pd.DataFrame) -> list[int]:
    """Towns smaller than a square can lose every vote. Each gets the square with its largest part, if the owner has others."""
    towns = g[g.town]
    count = np.zeros(int(places.id.max()) + 1, int)
    for a in tiles.values():
        count += np.bincount(a.ravel(), minlength=len(count))
    lost = towns[count[towns.id] == 0].drop_duplicates("id")
    lost = lost.assign(people=lost.id.map(places.set_index("id").people)).sort_values("people", ascending=False)
    left = []
    for shape, i in zip(lost.geometry, lost.id):
        west, south, east, north = shape.bounds
        c0, c1 = int((west - WEST) // SIZE), int((east - WEST) // SIZE)
        r0, r1 = int((NORTH - north) // SIZE), int((NORTH - south) // SIZE)
        part = draw([shape], [1], c0, r0, c1 - c0 + 1, r1 - r0 + 1, 40)
        part = part.reshape(r1 - r0 + 1, 40, c1 - c0 + 1, 40).sum(axis=(1, 3))
        for r, c in sorted(zip(*np.nonzero(part)), key=lambda rc: -part[rc]):
            key = ((c0 + c) // TILE, (r0 + r) // TILE)
            where = ((r0 + r) % TILE, (c0 + c) % TILE)
            owner = tiles[key][where]
            if count[owner] > 1:
                tiles[key][where] = i
                count[owner] -= 1
                count[i] += 1
                break
        else:
            left.append(i)
    print(f"{len(lost)} towns had no square of their own; {len(left)} still have none", flush=True)
    return left


def main() -> None:
    start = time.time()
    places = pd.read_csv(ROOT / "build/places.csv", dtype={"code": str}, keep_default_na=False, na_values=[""])
    g = layers(places)
    print(f"{len(g)} shapes, {time.time() - start:.0f} s", flush=True)
    index = shapely.STRtree(g.geometry.values)
    jobs = []
    for y in range(-(-ROWS // TILE)):
        for x in range(-(-COLUMNS // TILE)):
            west, north = WEST + (x * TILE - COAST) * SIZE, NORTH - (y * TILE - COAST) * SIZE
            side = (TILE + 2 * COAST) * SIZE
            found = np.sort(index.query(shapely.box(west, north - side, west + side, north), predicate="intersects"))
            if len(found):
                part = g.iloc[found]
                jobs.append(((x, y), shapely.to_wkb(part.geometry.values), part.id.values, part.soft.values, part.town.values))
    print(f"{len(jobs)} tiles, {sum(j[4].any() for j in jobs)} with towns, {time.time() - start:.0f} s", flush=True)
    with ProcessPoolExecutor(6) as pool:
        tiles = dict(pool.map(one_tile, jobs, chunksize=4))
    print(f"drawn, {time.time() - start:.0f} s", flush=True)
    left = rescue(tiles, g, places)
    if left:
        print(places[places.id.isin(left)][["country", "code", "name", "people"]].head(30).to_string())
    squares.FILE.parent.mkdir(parents=True, exist_ok=True)
    np.savez(squares.FILE, **squares.pack(tiles))
    print(f"{squares.FILE.name}: {squares.FILE.stat().st_size / 1e6:.2f} MB, {time.time() - start:.0f} s", flush=True)
    for key in [(35, 5), (12, 9), *list(tiles)[::97]]:  # reading back gives the same
        if key in tiles and not np.array_equal(squares.tile(*key), tiles[key]):
            raise SystemExit(f"tile {key} doesn't come back as it was")


if __name__ == "__main__":
    main()
