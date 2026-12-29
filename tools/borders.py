"""The official borders of the towns, with the codes of the tables, on the projection of the population map.

python tools/borders.py [FR IT BR US PL CT DE NO PT]   ->   build/borders/<country>.parquet
"""

import json
import re
import sys
import unicodedata
import zipfile
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import pandas as pd
from sources import ROOT, answer, file

MAP = "ESRI:54009"
OUT = ROOT / "build" / "borders"


def inside(name: str, pattern: str) -> gpd.GeoDataFrame:
    """One layer of a zip file."""
    path = file(name)
    with zipfile.ZipFile(path) as z:
        inner = [n for n in z.namelist() if re.search(pattern, n) and "__MACOSX" not in n]
    return gpd.read_file(f"/vsizip/{path.as_posix()}/{inner[0]}")


def plain(name: str) -> str:
    """A name without accents, capitals and other signs, and with its article in front."""
    name = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower().strip()
    behind = re.match(r"(.*), (el|la|l'|els|les|es|sa)$", name)
    return re.sub(r"[^a-z]", "", behind[2] + behind[1] if behind else name)


def france() -> gpd.GeoDataFrame:
    """The newest borders of the mapping agency IGN. Towns that merged since 2024 come from its borders of 2024."""
    def ask(name: str, layer: str, **more) -> gpd.GeoDataFrame:
        j = answer(f"fr_ign/{name}", "https://data.geopf.fr/wfs/ows", {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": layer, "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:4326", **more})
        return gpd.GeoDataFrame.from_features(j["features"], crs=4326)

    with ThreadPoolExecutor(3) as pool:
        now = pd.concat(pool.map(lambda i: ask(f"now_{i}", "ADMINEXPRESS-COG-CARTO.LATEST:commune", COUNT=2500, STARTINDEX=i * 2500, SORTBY="code_insee"), range(14)))
    now = now.rename(columns={"code_insee": "code"})[["code", "geometry"]]
    table = pd.read_csv(ROOT / "build/tables/FR.csv", dtype={"code": str}, keep_default_na=False).code
    gone = sorted(set(table) - set(now.code))
    old = ask("2024", "ADMINEXPRESS-COG.2024:commune", CQL_FILTER="insee_com IN ('" + "','".join(gone) + "')").rename(columns={"insee_com": "code"})[["code", "geometry"]]
    # The town that they are a part of now takes what is left of the new town.
    new = ~now.code.isin(table) | now.intersects(old.union_all())
    rest = now[new].assign(geometry=now.geometry[new].difference(old.union_all().buffer(0.001)))
    print(f"France: {len(now)} towns now, {now.code.nunique()} codes; {len(gone)} towns of 2024 are gone, {len(old)} of them found: {gone[:8]}")
    return pd.concat([now[~new], rest, old], ignore_index=True)


def italy() -> gpd.GeoDataFrame:
    return inside("it_borders", r"Com\d+_g[^/]*\.shp$").rename(columns={"PRO_COM_T": "code"})


def brazil() -> gpd.GeoDataFrame:
    return gpd.read_file(file("br_borders")).set_crs(4326, allow_override=True).rename(columns={"codarea": "code"})


def usa() -> gpd.GeoDataFrame:
    return inside("us_borders", r"\.shp$").rename(columns={"GEOID": "code"})


def germany() -> gpd.GeoDataFrame:
    g = inside("de_borders", r"KRS\.shp$")
    return g[g.GF == 4].rename(columns={"AGS": "code"})  # 4 = land, 2 = water


def norway() -> gpd.GeoDataFrame:
    path = file("no_borders")
    with zipfile.ZipFile(path) as z:
        text = json.loads(z.read(z.namelist()[0]))  # several layers in one file, which geopandas can't open
    part = text["Kommune"] if "Kommune" in text else text
    towns = [f for f in part["features"] if f["properties"].get("kommunenummer")]  # the others are border lines
    return gpd.GeoDataFrame.from_features(towns, crs=25833).rename(columns={"kommunenummer": "code"})


def poland() -> gpd.GeoDataFrame:
    g = inside("pl_borders", r"gminy\.shp$").rename(columns={"JPT_KOD_JE": "code"})
    # The last digit is the kind of municipality. It changes when a village becomes a town.
    table = pd.read_csv(ROOT / "build/tables/PL.csv", dtype=str).code
    now = dict(zip(table.str[:6], table))
    known = g.code.isin(table)
    g.loc[~known, "code"] = g.code[~known].str[:6].map(now)
    return g


def portugal() -> gpd.GeoDataFrame:
    return gpd.read_file(file("pt_borders")).rename(columns={"DICO": "code"})


def catalonia() -> gpd.GeoDataFrame:
    g = gpd.read_file(file("ct_borders"))
    middle = g.geometry.representative_point()
    g = g[middle.x.between(0.15, 3.35) & middle.y.between(40.5, 42.9)].copy()
    table = pd.read_csv(ROOT / "build/tables/CT.csv", dtype=str)
    codes = dict(zip(table.name.map(plain), table.code))
    for before, now in {"Bigues i Riells": "Bigues i Riells del Fai", "Castell-Platja d'Aro": "Castell d'Aro, Platja d'Aro i s'Agaró",
                        "Masarac": "Masarac i Vilarnadal", "La Bisbal de Falset": "Bisbal de Montsant, la",
                        "Sant Carles de la Ràpita": "Ràpita, la"}.items():  # new names since the borders were drawn
        codes[plain(before)] = codes[plain(now)]
    g["code"] = g.shapeName.map(plain).map(codes)
    return g


ALL = {"FR": france, "IT": italy, "BR": brazil, "US": usa, "PL": poland, "CT": catalonia, "DE": germany, "NO": norway, "PT": portugal}


def main(country: str) -> None:
    g = ALL[country]()
    if country in ("US", "BR"):  # long straight borders bend on the projection of the map
        g["geometry"] = g.geometry.segmentize(0.05)
    g = g.to_crs(MAP)[["code", "geometry"]]
    g["geometry"] = g.geometry.simplify(20)  # metres; the grid has squares of 1 km
    table = pd.read_csv(ROOT / f"build/tables/{country}.csv", dtype={"code": str}).drop_duplicates("code").set_index("code")
    unknown = g[~g.code.isin(table.index)]
    without = table[~table.index.isin(g.code)]
    print(f"{country}: {len(g)} shapes, {g.code.nunique()} codes, {len(table)} towns in the table. "
          f"Not in the table: {len(unknown)} {unknown.code.tolist()[:12]}. "
          f"Without a border: {len(without)} with {without.people.sum():,.0f} people {without.name.tolist()[:12]}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    g[g.code.notna()].reset_index(drop=True).to_parquet(OUT / f"{country}.parquet")


if __name__ == "__main__":
    for country in sys.argv[1:] or ALL:
        main(country)
