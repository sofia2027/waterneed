"""The pictures of the guide, drawn with the library itself and the borders in build/borders.

python tools/pictures.py garda     ->   docs/media/example.png
python tools/pictures.py europe    ->   docs/media/towns.png
"""

import itertools
import sys

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import Transformer
from shapely.geometry import box as rectangle
from sources import ROOT, file

matplotlib.use("Agg")
sys.path.insert(0, str(ROOT / "src"))
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from matplotlib.patheffects import withStroke  # noqa: E402

import waterneed as wn  # noqa: E402
from waterneed import places, population, projection, shapes, squares  # noqa: E402

TITLE, TEXT, BOLD = (font_manager.FontProperties(fname=str(file(f"font_{x}"))) for x in ("title", "text", "bold"))
NIGHT, PANEL, EDGE, LAND, NONE, WHITE, MUTED, CYAN, YELLOW = (
    "#061a2b", "#0b2740", "#1d4a70", "#0f3352", "#24384a", "#e8f3fa", "#93b3ca", "#57c7f0", "#ffd24a")
STOPS = [(50, "#1c4a6e"), (100, "#3b86b3"), (160, "#ffe08a"), (250, "#ff9a4a"), (400, "#ff4f6d"), (600, "#c2124f")]


def at(litres):
    """The place of a number on the colour scale, from 0 for 50 litres to 1 for 600."""
    low, high = STOPS[0][0], STOPS[-1][0]
    return (np.log(np.clip(litres, low, high)) - np.log(low)) / (np.log(high) - np.log(low))


LITRES = LinearSegmentedColormap.from_list("litres", [(at(v), c) for v, c in STOPS])
PEOPLE = LinearSegmentedColormap.from_list("people", ["#174a70", "#2f86b5", CYAN, "#c9eefb", "#ffffff"])


class Page:
    """A picture with a coordinate system in pixels, y downwards."""

    def __init__(self, width: int, height: int):
        self.width, self.height, self.texts = width, height, []
        self.fig = plt.figure(figsize=(width / 100, height / 100), dpi=100, facecolor=NIGHT)

    def map(self, x: float, y: float, width: float, height: float, bounds) -> plt.Axes:
        ax = self.fig.add_axes([x / self.width, 1 - (y + height) / self.height, width / self.width, height / self.height])
        ax.set(xlim=(bounds[0], bounds[2]), ylim=(bounds[1], bounds[3]))
        ax.set_axis_off()
        return ax

    def cover(self) -> None:
        self.ax = self.fig.add_axes([0, 0, 1, 1], xlim=(0, self.width), ylim=(self.height, 0))
        self.ax.set_axis_off()
        self.ax.patch.set_alpha(0)

    def write(self, x, y, words, size, color=WHITE, font=TEXT, halo=0, **more):
        t = self.ax.text(x, y, words, fontproperties=font, fontsize=size * 0.72, color=color, zorder=20, **{"va": "baseline", **more})
        if halo:
            t.set_path_effects([withStroke(linewidth=halo * 0.72, foreground=NIGHT)])
        self.texts.append(t)

    def save(self, name: str) -> None:
        path = ROOT / "docs/media" / name
        self.fig.savefig(path, dpi=100, facecolor=NIGHT)
        Image.open(path).convert("RGB").quantize(256, dither=Image.Dither.NONE).save(path, optimize=True)  # a third of the size
        boxes = [(t.get_text(), t.get_window_extent()) for t in self.texts]
        boxes = [(w, rectangle(e.x0, e.y0 + 0.18 * e.height, e.x1, e.y1 - 0.2 * e.height)) for w, e in boxes]
        for (a, p), (b, q) in itertools.combinations(boxes, 2):
            if p.intersection(q).area > 60:
                print("text on text:", a, "|", b)
        for a, p in boxes:
            if p.bounds[0] < 14 or p.bounds[2] > self.width - 14 or p.bounds[1] < 0 or p.bounds[3] > self.height:
                print("at the edge:", a)
        print(path.name, path.stat().st_size // 1000, "kB")


def garda() -> None:
    """People x litres = water, for the towns around Lake Garda."""
    box, crs = (10.50, 45.42, 10.90, 45.92), "EPSG:32632"
    need = wn.need(box=box)
    towns = need.towns.set_index("code")
    frame = gpd.GeoSeries([rectangle(*box).segmentize(0.01)], crs="EPSG:4326").to_crs(crs)
    area = frame.iloc[0]
    borders = gpd.read_parquet(ROOT / "build/borders/IT.parquet").set_index("code").to_crs(crs)
    borders = gpd.clip(borders[borders.intersects(area)], area)
    litres = wn.per_person("Italy").set_index("code").used[borders.index]
    lakes = gpd.read_file(f"/vsizip/{file('lakes').as_posix()}", bbox=box).to_crs(crs)
    lakes["geometry"] = lakes.buffer(-250).buffer(500).buffer(-250).intersection(area)  # softer corners

    # The squares of the population map
    to_local = Transformer.from_crs("ESRI:54009", crs, always_xy=True)
    cover = dict(shapes.cover(shapes.polygons(shapes.from_box(box)), 1000))
    corners, people, of = [], [], []
    for (col, row), here in population.tiles(cover, need.year, 1000):
        r, c = np.nonzero((cover[col, row] > 0) & (here >= 1))
        people.append(here[r, c])
        of.append(squares.tile(col, row)[r, c])
        x = projection.WEST + (col * squares.TILE + c)[:, None] * 1000 + np.array([0, 1000, 1000, 0])
        y = projection.NORTH - (row * squares.TILE + r)[:, None] * 1000 - np.array([0, 0, 1000, 1000])
        corners.append(np.stack(to_local.transform(x, y), axis=-1))
    corners, people, of = np.concatenate(corners), np.concatenate(people), places.table().code.reindex(np.concatenate(of)).to_numpy()
    # The circle of a town lies where most of its people live.
    weights = pd.DataFrame({"x": corners[:, :, 0].mean(1) * people, "y": corners[:, :, 1].mean(1) * people, "n": people}).groupby(of).sum()
    middles = weights[["x", "y"]].div(weights.n, axis=0).reindex(towns.index)

    left, bottom, right, top = area.bounds
    wide, gap, margin, y0 = 540, 90, 100, 250
    high = wide * (top - bottom) / (right - left)
    page = Page(2 * margin + 3 * wide + 2 * gap, int(y0 + high + 330))
    maps = [page.map(margin + i * (wide + gap), y0, wide, high, area.bounds) for i in range(3)]
    for ax in maps:
        gpd.GeoSeries([area], crs=crs).plot(ax=ax, color=LAND, edgecolor="none", zorder=1)
    def level(n):
        return np.log10(np.clip(n, 10, 5000) / 10) / np.log10(500)
    squares_ = PolyCollection(corners, facecolors=PEOPLE(level(people)), edgecolors=LAND, linewidths=0.4, zorder=3)
    maps[0].add_collection(squares_)
    squares_.set_clip_path(plt.Polygon(np.array(area.exterior.coords), transform=maps[0].transData))
    borders.plot(ax=maps[1], color=LITRES(at(litres.to_numpy())), edgecolor=NIGHT, linewidth=0.8, zorder=3)
    borders.boundary.plot(ax=maps[2], color=EDGE, linewidth=0.8, zorder=3)
    for ax in maps:
        lakes.plot(ax=ax, color="#0a2033", edgecolor=EDGE, linewidth=1.2, zorder=2 if ax is maps[0] else 4)
        ax.set(xlim=(left, right), ylim=(bottom, top))
    size = (wide / (right - left)) ** 2 * 72 ** 2 / 100 ** 2  # from m² to points²
    metres2 = 1250.0  # of circle for each m³ a day
    maps[2].scatter(middles.x, middles.y, s=towns.m3_per_day * metres2 * size * 4 / np.pi, clip_on=False, color=CYAN, alpha=0.85, edgecolor=NIGHT, linewidth=0.8, zorder=6)

    page.cover()
    page.write(margin - 4, 112, "How much water do the towns around Lake Garda need?", 68, font=TITLE)
    page.write(margin, 168, "One box on the map, 31 by 56 km. waterneed counts the people in it, and gives every town its own official number.", 29, MUTED)
    heads = ["People", "Litres per person per day", "Water per day"]
    for i, head in enumerate(heads):
        x = margin + i * (wide + gap)
        page.write(x, y0 - 18, head, 32, font=BOLD)
        if i:
            page.write(x - gap / 2, y0 + high / 2 + 20, "×" if i == 1 else "=", 72, YELLOW, BOLD, ha="center")
    # legends
    y = y0 + high + 44
    x = margin
    for n, words in ((10, "10"), (100, "100"), (1000, "1,000"), (5000, "5,000 per km²")):
        page.ax.add_patch(plt.Rectangle((x, y - 20), 24, 24, color=PEOPLE(level(n))))
        page.write(x + 33, y, words, 24, MUTED)
        x += 62 + 14 * len(words)
    x = margin + wide + gap
    page.ax.imshow(np.linspace(0, 1, 300)[None], extent=(x, x + wide, y - 6, y - 22), cmap=LITRES, aspect="auto")
    page.ax.set(xlim=(0, page.width), ylim=(page.height, 0))
    for v in (50, 100, 200, 400, 600):
        page.write(x + at(v) * wide, y + 22, f"{v}", 24, MUTED, ha={50: "left", 600: "right"}.get(v, "center"))
    x = margin + 2 * (wide + gap)
    for n in (1000, 10000):
        r = np.sqrt(n * metres2 / np.pi) * wide / (right - left)
        page.ax.add_patch(plt.Circle((x + r, y - 8), r, color=CYAN, alpha=0.85))
        page.write(x + 2 * r + 12, y, f"{n:,} m³", 24, MUTED)
        x += 2 * r + 170
    # numbers
    y = y0 + high + 132
    for i, (big, small) in enumerate((
            (f"{need.people:,}", "people in 2025"), (f"{need.litres:.0f} litres", f"on average. All of Italy: {wn.need(country='Italy').litres:.0f}"),
            (f"{need.m3_per_day:,.0f} m³", "likely between {} and {}".format(*[f"{round(v, -3):,.0f}" for v in (need.low, need.high)])))):
        x = margin + i * (wide + gap)
        page.write(x, y, big, 56, YELLOW, TITLE)
        page.write(x, y + 40, small, 26)
    page.write(margin, page.height - 74, "The litres are of 2018 and count all tap water, so the hotels at the lake are in them. The people of each square are matched to the official count of its town.", 23, MUTED)
    page.write(margin, page.height - 40, "Data: GHSL population map, European Commission; Istat (litres, counts, borders); Natural Earth (lakes).", 23, MUTED)
    page.save("example.png")
    for name, row in towns.nlargest(6, "m3_per_day").iterrows():
        print(row["name"], row.people, row.litres, round(row.m3_per_day))


def europe() -> None:
    """Litres per person per day of every town, district or region, and of the countries with one number."""
    from make_places import world, world_regions
    crs, frame, top, bottom, width = "EPSG:3035", (2_560_000, 1_390_000, 5_860_000), 296, 2310, 2000
    scale = width / (frame[2] - frame[0])
    bounds = (frame[0], frame[1], frame[2], frame[1] + (bottom - top) / scale)
    t = places.table()
    ids = {(c, k): i for i, c, k in zip(t.index, t.country, t.code)}
    detailed = {"FR": "FR", "IT": "IT", "DE": "DE", "NO": "NO", "PL": "PL", "PT": "PT", "CT": "ES"}

    def in_frame(g):
        return g[g.intersects(rectangle(*bounds).buffer(50_000))]
    europe_ = in_frame(gpd.clip(world(), (-32, 25, 60, 73)).to_crs(crs))
    regions = world_regions()
    regions = in_frame(regions[regions.iso_a2.isin(["ES", "SE"]) & (regions.code != "ES-CT")].to_crs(crs)).dissolve("code", as_index=False)
    regions["litres"] = [t.used[ids[c, k]] for c, k in zip(regions.iso_a2, regions.code)]
    layers = [regions]
    for table, country in detailed.items():
        g = gpd.read_parquet(ROOT / f"build/borders/{table}.parquet")
        g = in_frame(g[g.code.notna()].to_crs(crs))
        g["geometry"] = g.simplify(150)
        if table in ("NO", "PL"):  # their towns reach into the sea
            g["geometry"] = g.buffer(0).intersection(europe_.geometry[europe_.code == country].union_all())
        own = t.reindex([ids.get((country, k), 0) for k in g.code])
        g["litres"] = own.used.where(own.step == "own").to_numpy() if table != "CT" else own.used.to_numpy()
        if table == "CT":
            g = g.dissolve(own.parent.to_numpy())
        layers.append(g)
    mosaic = pd.concat([g[["litres", "geometry"]] for g in layers], ignore_index=True)
    one = europe_[~europe_.code.isin([*detailed.values(), "SE"])].copy()
    one["litres"] = [t.used[ids[c, c]] for c in one.code]

    page = Page(width, 2500)
    m = page.map(0, top, width, bottom - top, bounds)
    europe_.plot(ax=m, color=NONE, edgecolor="none", zorder=1)
    known = one[one.litres.notna()]
    known.plot(ax=m, color=LITRES(at(known.litres.to_numpy())), edgecolor="none", zorder=2)
    known = mosaic[mosaic.litres.notna()]
    known.plot(ax=m, color=LITRES(at(known.litres.to_numpy())), edgecolor="face", linewidth=0.25, zorder=3)
    regions.boundary.plot(ax=m, color=NIGHT, linewidth=0.5, zorder=4)
    europe_.boundary.plot(ax=m, color=NIGHT, linewidth=1.3, zorder=5)
    m.set(xlim=(bounds[0], bounds[2]), ylim=(bounds[1], bounds[3]))
    m.set_aspect("auto")
    page.cover()
    x = 84
    page.write(x - 4, 146, "The same country, very different towns", 107, font=TITLE)
    page.write(x, 212, "Litres of tap water per person per day. The mosaics show the official number of each town, district or", 35.5, MUTED)
    page.write(x, 260, "region. The plain countries have one number for the whole country, and the grey ones none.", 35.5, MUTED)

    # The range of the towns, on the same colours as the map
    p = wn.per_person()
    p = p[(p.litres_from == "own") & p.region.notna()]
    rows = p[p.country.isin(["Norway", "Italy", "Portugal", "France", "Poland", "Germany"])].groupby("country").used.quantile([0.05, 0.95]).unstack()
    rows["average"] = [wn.need(country=c).litres for c in rows.index]
    rows = rows.sort_values(0.95, ascending=False)
    y0, wide, high = 312, 744, 339
    page.ax.add_patch(FancyBboxPatch((x, y0), wide, high, boxstyle="round,pad=0,rounding_size=14", fc=PANEL, ec=EDGE, lw=1.6, zorder=8))
    page.write(x + 28, y0 + 50, "Nine in ten towns lie in this range", 31, font=BOLD)
    def on(v):
        return x + 196 + at(v) * 508
    for i, (country, r) in enumerate(rows.iterrows()):
        y = y0 + 90 + i * 33
        page.ax.imshow(np.linspace(at(r[0.05]), at(r[0.95]), 200)[None], extent=(on(r[0.05]), on(r[0.95]), y + 6.5, y - 6.5), cmap=LITRES, vmin=0, vmax=1, aspect="auto", zorder=10)
        page.write(x + 28, y + 9.5, country, 26.5)
        page.ax.scatter([on(r.average)], [y], s=92, color=WHITE, edgecolor=PANEL, linewidth=2, zorder=12)
    page.ax.set(xlim=(0, page.width), ylim=(page.height, 0))
    y = y0 + 90 + len(rows) * 33 - 12
    for v in (50, 100, 200, 400, 600):
        if v < 600:
            page.ax.plot([on(v)] * 2, [y0 + 70, y], color=EDGE, lw=1.3, zorder=9)
        page.write(on(v), y + 30, f"{v}", 26, MUTED, ha="center")
    page.write(x + 28, y + 30, "Litres", 26, MUTED)
    page.ax.scatter([x + wide - 142], [y0 + 40], s=104, color=WHITE, zorder=12)
    page.write(x + wide - 128, y0 + 50, "average", 26, MUTED)

    names = {"GB": (3_560, 3_330), "CZ": (4_660, 2_960), "AT": (4_640, 2_715), "HU": (4_990, 2_700), "RO": (5_430, 2_660), "BG": (5_560, 2_330), "GR": (5_390, 1_880),
             "BY": (5_546, 3_518), "LT": (5_260, 3_640), "DK": (4_280, 3_660), "NL": (4_010, 3_236), "BE": (3_905, 3_088), "CH": (4_160, 2_650), "RS": (5_120, 2_370)}
    for code, (east, north) in names.items():
        px, py = (east * 1000 - bounds[0]) * scale, bottom - (north * 1000 - bounds[1]) * scale
        page.write(px, py, places.country_name(code), 26, font=BOLD, halo=5, ha="center")
        page.write(px, py + 27, f"{t.used[ids[code, code]]:.0f}", 26, halo=5, ha="center")
    for i, line in enumerate((
            "What is counted differs. Norway, Poland, Spain, Sweden: homes. France and Germany: homes and small businesses. Italy and Portugal: all tap water,",
            "so towns with many guests stand out. Plain countries: homes. The numbers are of 2018 to 2025, and the one of the United Kingdom is England's.",
            "Data: SSB, Statistics Poland, INE Spain, ACA, SCB, SISPEA, BBSR, Istat, INE Portugal, Eurostat, United Nations, Environment Agency. Borders: Kartverket,",
            "Polish state register, IGN France, BKG, Istat, DGT, IGN Spain, Natural Earth. Drawn with waterneed.")):
        page.write(x, 2364 + 36 * i, line, 25, MUTED)
    page.save("towns.png")
    print(rows.round(0).to_string())


if __name__ == "__main__":
    for name in sys.argv[1:] or ("garda", "europe"):
        globals()[name]()
