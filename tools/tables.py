"""One table per country: every town or district with its official litres and its official count of people.

Run: python tools/tables.py [FR IT BR US PL CT DE NO PT]      -> build/tables/<country>.csv

Columns: code, name, kind, parent, parent_name, litres, year, people, people_year
litres is empty when the source gives no number. Nothing is corrected here: doubtful numbers are only
marked later, in make_places.py.
"""

import io
import re
import sys
import warnings
import zipfile
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd

import sources

warnings.filterwarnings("ignore", message=".*parse is deprecated.*")
OUT = sources.ROOT / "build" / "tables"
CATALONIA = "https://analisi.transparenciacatalunya.cat/resource/"
COLUMNS = ["code", "name", "kind", "parent", "parent_name", "litres", "year", "people", "people_year"]


def number(column: pd.Series) -> pd.Series:
    return pd.to_numeric(column, errors="coerce")


def inside(name: str, pattern: str) -> io.BytesIO:
    """The file of a zip whose name fits the pattern."""
    with zipfile.ZipFile(sources.file(name)) as pack:
        found = [n for n in pack.namelist() if re.search(pattern, n) and "__MACOSX" not in n]
        if len(found) != 1:
            raise ValueError(f"{name}: {pattern} fits {found or pack.namelist()[:20]}")
        return io.BytesIO(pack.read(found[0]))


def france() -> pd.DataFrame:
    """Homes and similar users, per person served, 2024 (366 days). Several services in one municipality are added up."""
    kept = OUT / "fr_services.csv"
    if not kept.exists():  # the old Excel format takes a while
        s = pd.read_excel(inside("fr_services", r"\.xls"), sheet_name="Entités de gestion")
        s = s[["Id SISPEA de l'entité de gestion", "VP.063", "D101.0"]].set_axis(["service", "m3", "served"], axis=1)
        s.to_csv(kept, index=False)
    s = pd.read_csv(kept)
    s = s.assign(m3=number(s.m3), served=number(s.served)).drop_duplicates("service")
    s = s[(s.m3 > 0) & (s.served > 0)].set_index("service")
    m = pd.read_excel(inside("fr_members", r"\.xlsx"))
    m = m[m["Distribution"] == "Oui"]
    m = pd.DataFrame({"code": m["Code INSEE de la commune adhérente"].astype(str).str.zfill(5),
                      "service": m["Identifiant SISPEA de l'entité de gestion à laquelle la commune adhère"]})
    m = m.drop_duplicates().join(s, on="service")
    both = m[m.m3 > 0].groupby("code")[["m3", "served"]].sum()
    litres = both.m3 * 1000 / both.served / 366

    old = pd.read_csv(inside("fr_people22", "donnees_communes.csv"), sep=";", dtype={"COM": str, "DEP": str})
    # Paris, Marseille and Lyon stand there as districts, but their water is counted for the whole city.
    for districts, code, city in ((r"751\d\d", "75056", "Paris"), (r"132\d\d", "13055", "Marseille"), (r"6938\d", "69123", "Lyon")):
        part = old.COM.str.fullmatch(districts)
        whole = old[part].iloc[:1].assign(COM=code, Commune=city, PMUN=old.PMUN[part].sum())
        old = pd.concat([old[~part], whole], ignore_index=True)
    area = pd.read_csv(inside("fr_people22", "donnees_departements.csv"), sep=";", dtype=str).set_index("DEP")["Département"]
    new = pd.read_excel(sources.file("fr_people"), header=5, dtype={"CODGEO": str}).set_index("CODGEO")
    new.loc["75056", ["PMUN2022", "PMUN2025"]] = new[new.index.str.startswith("751")][["PMUN2022", "PMUN2025"]].sum()
    t = pd.DataFrame({"code": old.COM, "name": old.Commune, "kind": "municipality", "parent": old.DEP})
    t["parent_name"] = t.parent.map(area)
    t["litres"], t["year"] = t.code.map(litres), 2024
    # The newest count has the borders of 2026. Where its number for 2022 is the same as in the borders of 2024,
    # the municipality hasn't changed, and the count of 2025 fits. Elsewhere the count of 2022 stays.
    same = (t.code.map(new.PMUN2022) == old.PMUN.values).values
    t["people"] = np.where(same, t.code.map(new.PMUN2025), old.PMUN)
    t["people_year"] = np.where(same, 2025, 2022)
    print("France: municipalities with other borders since 2024:", int((~same).sum()))
    return t


def italy_people(name: str) -> pd.Series:
    # One town near Turin is really called "None", so words like this must not be read as "no value".
    d = pd.read_csv(inside(name, r"\.csv"), sep=";", skiprows=1, dtype={"Codice comune": str}, keep_default_na=False)
    d = d[number(d["Età"]) == 999]  # the row with all ages
    return d.set_index("Codice comune")[["Comune", "Totale"]]


def italy() -> pd.DataFrame:
    """All delivered tap water per resident, 2018. Borders of 1 January 2018, which fit the water numbers best."""
    d = sources.answer("it_water", "https://esploradati.istat.it/SDMXWS/rest/data/12_60_DF_DCCV_CONSACQUA_2?startPeriod=2018&endPeriod=2018",
                       headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"})
    d = pd.read_csv(io.StringIO(d), dtype=str)
    d = d[(d.DATA_TYPE == "ACQ_EROG") & (d.TIME_PERIOD == "2018") & d.REF_AREA.str.fullmatch(r"\d{6}")]
    water = number(d.set_index("REF_AREA").OBS_VALUE)  # 1,000 m³ a year
    old, new = italy_people("it_people19"), italy_people("it_people")

    def towns(name: str) -> gpd.GeoDataFrame:
        with zipfile.ZipFile(sources.file(name)) as pack:
            path = [n for n in pack.namelist() if re.search(r"/Com\d+_g[^/]*\.shp$", n)][0]
        return gpd.read_file(f"/vsizip/{sources.file(name).as_posix()}/{path}")[["PRO_COM_T", "COD_PROV", "COMUNE", "geometry"]]

    before, after = towns("it_borders"), towns("it_borders26")
    with zipfile.ZipFile(sources.file("it_borders")) as pack:
        path = [n for n in pack.namelist() if re.search(r"/ProvCM\d+_g[^/]*\.shp$", n)][0]
    p = gpd.read_file(f"/vsizip/{sources.file('it_borders').as_posix()}/{path}", ignore_geometry=True)
    province = dict(zip(p.COD_PROV.astype(int), p["DEN_UTS" if "DEN_UTS" in p else "DEN_PCM"]))

    # Codes change when provinces change, so towns of 2018 and 2026 are compared by their size on the map.
    points = gpd.GeoDataFrame({"code": before.PRO_COM_T, "size18": before.area}, geometry=before.representative_point(), crs=before.crs)
    pair = gpd.sjoin(points, after.assign(size26=after.area).to_crs(before.crs), predicate="within").drop_duplicates("code").set_index("code")
    merged = pair.duplicated("PRO_COM_T", keep=False)  # two towns of 2018 inside one town of 2026
    pair = pair[~merged & (pair.size26 / pair.size18 - 1).abs().lt(0.1)]
    t = pd.DataFrame({"code": before.PRO_COM_T.values, "kind": "municipality", "parent": before.COD_PROV.astype(int).astype(str).str.zfill(3).values})
    t["name"] = before.COMUNE.values
    t["name"] = t.code.map(old.Comune).fillna(t.name)
    t["parent_name"] = t.parent.astype(int).map(province)
    t["litres"], t["year"] = t.code.map(water) * 1e6 / t.code.map(old.Totale) / 365, 2018
    newest = t.code.map(pair.PRO_COM_T).map(new.Totale)
    t["people"] = newest.fillna(t.code.map(old.Totale))
    t["people_year"] = np.where(newest.notna(), 2026, 2019)
    print("Italy: municipalities with other borders since 2018:", int(newest.isna().sum()))
    return t


def brazil() -> pd.DataFrame:
    """Homes, per connected person, 2025 (indicator IAG2007)."""
    book = zipfile.ZipFile(sources.file("br_water"))
    name = [n for n in book.namelist() if re.search(r"Indicadores_Base.Municipal_2025\.xlsx$", n)][0]
    w = pd.read_excel(io.BytesIO(book.read(name)), sheet_name="Indicadores de Gestão", header=11)
    w.columns = [str(c).strip() for c in w.columns]
    litres = number(w.assign(code=number(w.cod_IBGE)).dropna(subset="code").assign(code=lambda x: x.code.astype(int).astype(str)).set_index("code").IAG2007)
    j = sources.answer("br_people/2025", "https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2025/variaveis/9324", {"localidades": "N6[all]"})
    rows = [(s["localidade"]["id"], *s["localidade"]["nome"].rsplit(" - ", 1), s["serie"]["2025"]) for s in j[0]["resultados"][0]["series"]]
    t = pd.DataFrame(rows, columns=["code", "name", "short", "people"])
    states = sources.answer("br_states", "https://servicodados.ibge.gov.br/api/v1/localidades/estados")
    t["parent"], t["parent_name"] = t.code.str[:2], t.code.str[:2].map({str(s["id"]): s["nome"] for s in states})
    t["kind"], t["litres"], t["year"] = "municipality", t.code.map(litres[~litres.index.duplicated()]), 2025
    t["people"], t["people_year"] = number(t.people), 2025
    return t


def usa() -> pd.DataFrame:
    """Homes, per person served by a public supply, 2015. Counties of 2018, the same as in 2015."""
    w = pd.read_csv(sources.file("us_water"), skiprows=1, dtype=str)
    w["litres"] = number(w["DO-PSPCp"]) * 3.785411784
    w["people15"] = number(w["TP-TotPop"]) * 1000
    c = pd.read_csv(sources.file("us_people"), encoding="latin1", dtype={"STATE": str, "COUNTY": str})
    c["code"] = c.STATE + c.COUNTY
    people = c[c.COUNTY != "000"].set_index("code").POPESTIMATE2025.astype(float)
    people["02261"] = people["02063"] + people["02066"]  # Valdez-Cordova in Alaska was split in 2019
    k = pd.read_csv(sources.file("us_people21"), encoding="latin1", dtype={"STATE": str, "COUNTY": str})
    k = k[(k.STATE == "09") & (k.COUNTY != "000")]  # Connecticut stopped using its counties in 2022
    connecticut = pd.Series(k.POPESTIMATE2021.astype(float).values, index=k.STATE + k.COUNTY)
    states = c[c.COUNTY == "000"].set_index("STATE").STNAME.to_dict() | {"72": "Puerto Rico", "78": "U.S. Virgin Islands"}
    t = pd.DataFrame({"code": w.FIPS, "name": w.COUNTY.str.strip(), "kind": "county", "parent": w.STATEFIPS})
    t["parent_name"] = t.parent.map(states)
    t["litres"], t["year"] = w.litres.where(w.litres > 0), 2015
    t["people"] = t.code.map(people)
    t["people_year"] = 2025
    old = t.code.isin(connecticut.index)
    t.loc[old, "people"], t.loc[old, "people_year"] = t.code[old].map(connecticut), 2021
    rest = t.people.isna()  # Puerto Rico and the Virgin Islands: the count that the water survey used
    t.loc[rest, "people"], t.loc[rest, "people_year"] = w.people15[rest], 2015
    print("USA: counted in 2015 only:", t[rest].groupby("parent_name").size().to_dict())
    return t


def poland() -> pd.DataFrame:
    """Homes, per person who uses the public water supply, 2025."""
    root = "https://bdl.stat.gov.pl/api/v1/"

    def pages(variable: int) -> pd.DataFrame:
        def page(p: int) -> dict:
            return sources.answer(f"pl_data/{variable}_{p}", f"{root}data/by-variable/{variable}",
                                  {"unit-level": 6, "year": 2025, "page-size": 100, "page": p, "format": "json"})
        first = page(0)
        with ThreadPoolExecutor(4) as pool:
            rest = list(pool.map(page, range(1, (first["totalRecords"] + 99) // 100)))
        return pd.DataFrame([(u["id"], u["name"], u["values"][0]["val"]) for j in [first] + rest for u in j["results"]], columns=["unit", "name", "value"])

    water, people = pages(1726312), pages(72305).set_index("unit").value
    t = water[water.unit.str[-1].isin(list("123"))].copy()  # whole municipalities, not their town and rural parts
    t["code"] = t.unit.str[2:4] + t.unit.str[7:9] + t.unit.str[9:12]
    t["kind"] = t.unit.str[-1].map({"1": "town", "2": "rural municipality", "3": "town with villages"})
    names = {}
    for p in range(4):
        for u in sources.answer(f"pl_data/counties_{p}", root + "units", {"level": 5, "page-size": 100, "page": p, "format": "json"})["results"]:
            names[u["id"][2:4] + u["id"][7:9]] = u["name"]
    t["parent"] = t.code.str[:4]
    t["parent_name"] = t.parent.map(names)
    t["litres"], t["year"] = t.value.where(t.value > 0) * 1000 / 365, 2025
    t["people"], t["people_year"] = t.unit.map(people), 2025
    return t


def catalonia() -> pd.DataFrame:
    """The towns and their people. For single towns, the only published number also counts factories and private wells, so the
    litres come from the comarca around them (see below)."""
    d = pd.DataFrame(sources.answer("ct_people", CATALONIA + "8aaj-ypcb.json", {
        "$select": "codi_municipi,municipi,codi_comarca,comarca,any,_01_pob_total,_55_ma_consum_aigua", "$limit": 60000}))
    d["any"], d["people"] = number(d["any"]), number(d["_01_pob_total"])
    d = d[d.codi_municipi.str.fullmatch(r"\d{6}")]
    now = d[d["any"] == 2024].drop_duplicates("codi_municipi")
    t = pd.DataFrame({"code": now.codi_municipi.str[:5], "name": now.municipi, "kind": "municipality",
                      "parent": now.codi_comarca.astype(str).str.zfill(2), "parent_name": now.comarca})
    t["litres"], t["year"] = np.nan, np.nan
    newest = d[(d.people > 0)].sort_values("any").drop_duplicates("codi_municipi", keep="last").set_index("codi_municipi")
    t["people"], t["people_year"] = now.codi_municipi.map(newest.people), now.codi_municipi.map(newest["any"])
    return t


def comarcas() -> pd.DataFrame:
    """The 43 comarcas of Catalonia since 2012: homes on the public network, per resident."""
    d = pd.DataFrame(sources.answer("ct_water", CATALONIA + "2gws-ubmt.json", {"$limit": 5000}))
    t = pd.DataFrame({"code": d.codi_comarca.str.zfill(2), "year": number(d["any"]), "people": number(d["poblaci"])})
    return t.assign(litres=number(d.dom_stic_xarxa) * 1000 / t.people / (365 + (t.year % 4 == 0)))


def germany() -> pd.DataFrame:
    """Homes and small businesses, per resident, 2022. 400 districts."""
    root, ask = "https://www.inkar.de", {"IndicatorCollection": [{"Gruppe": "273"}], "SpaceCollection": [{"level": "KRE"}]}
    years = next(iter(plain(sources.answer("de_water/years", root + "/Wizard/GetM%C3%B6glich", send=ask | {"TimeCollection": ""})).values()))
    times = [{"group": x["Gruppe"], "indicator": x["IndID"], "time": x["ZeitID"], "level": x["RaumID"]} for x in years]
    d = plain(sources.answer("de_water/table", root + "/Table/GetDataTable", send=ask | {"TimeCollection": times, "pageorder": "1"}))
    d = pd.DataFrame(next(iter(d.values())) if isinstance(d, dict) else d)
    d = d[d.ZeitID.astype(str) == "2022"]
    litres = number(d.set_index(d["Schlüssel"].astype(str).str.zfill(5)).Wert)
    c = pd.read_excel(sources.file("de_people"), sheet_name=1, header=None, skiprows=2, dtype=str)
    c = c[c[0].notna()]
    states = c[c[0].str.fullmatch(r"\d\d")].set_index(0)[1].str.strip().to_dict()
    c = c[c[0].str.fullmatch(r"\d{5}")]
    t = pd.DataFrame({"code": c[0], "name": c[2].str.strip(), "kind": c[1].str.strip()})
    t["kind"] = np.where(t.kind.str.contains("reis") & ~t.kind.str.contains("reisfrei"), "district", "city")
    t["parent"] = t.code.str[:2]
    t["parent_name"] = t.parent.map(states)
    t["litres"], t["year"] = t.code.map(litres), 2022
    t["people"], t["people_year"] = number(c[5].str.replace(r"\s", "", regex=True)), 2024
    return t


def plain(value):
    """INKAR sends JSON that is packed as text once more."""
    import json
    return json.loads(value) if isinstance(value, str) else value


def norway() -> pd.DataFrame:
    """Homes, per person, 2025. Municipalities of 2024."""
    j = sources.answer("no_water", "https://data.ssb.no/api/pxwebapi/v2/tables/11787/data",
                       {"lang": "no", "valueCodes[ContentsCode]": "KOSVREGesthushfo0000", "valueCodes[Tid]": "2025",
                        "valueCodes[KOKkommuneregion0000]": "*", "outputFormat": "json-stat2"})
    area = j["dimension"]["KOKkommuneregion0000"]["category"]
    values = pd.Series(j["value"], index=sorted(area["index"], key=area["index"].get), dtype=float)
    p = sources.answer("no_people", "https://data.ssb.no/api/v0/en/table/07459", send={
        "query": [{"code": "Region", "selection": {"filter": "all", "values": ["*"]}}, {"code": "Tid", "selection": {"filter": "item", "values": ["2026"]}}],
        "response": {"format": "json-stat2"}})
    region = p["dimension"]["Region"]["category"]
    count = pd.Series(p["value"], index=sorted(region["index"], key=region["index"].get), dtype=float)
    count = count[count.index.str.fullmatch(r"\d{4}") & (count > 0)]
    t = pd.DataFrame({"code": count.index, "people": count.values, "people_year": 2026, "kind": "municipality"})
    t["name"] = t.code.map(region["label"]).str.replace(r"\s*\(\d{4}-?\d*\)$", "", regex=True)
    t["parent"] = t.code.str[:2]
    t["parent_name"] = t.parent.map(region["label"]).str.replace(r"\s*\(\d{4}-?\d*\)$", "", regex=True)
    t["litres"], t["year"] = t.code.map(values), 2025
    return t


def portugal() -> pd.DataFrame:
    """All delivered tap water per resident, 2023. Portugal gives m³ a year with one decimal."""
    root = "https://www.ine.pt/ine/json_indicador/pindica.jsp"
    w = sources.answer("pt_water", root, {"op": 2, "varcd": "0013560", "lang": "PT"})[0]["Dados"]
    p = sources.answer("pt_people", root, {"op": 2, "varcd": "0012918", "Dim1": "S7A2025", "Dim3": "T", "Dim4": "T", "lang": "PT"})[0]["Dados"]
    if list(w) != ["2023"] or list(p) != ["2025"]:
        raise ValueError(f"Portugal: years {list(w)} and {list(p)}")
    w, p = pd.DataFrame(w["2023"]).set_index("geocod"), pd.DataFrame(p["2025"]).set_index("geocod")
    names = p.geodsg.to_dict()
    p = p[p.index.str.len() == 7]
    t = pd.DataFrame({"code": p.index.str[-4:], "name": p.geodsg.values, "kind": "municipality", "parent": p.index.str[:3]})
    t["parent_name"] = t.parent.map(names)
    t["litres"], t["year"] = (number(w.valor).reindex(p.index).values * 1000 / 365), 2023
    t["people"], t["people_year"] = number(p.valor).values, 2025
    return t


ALL = {"FR": france, "IT": italy, "BR": brazil, "US": usa, "PL": poland, "CT": catalonia, "DE": germany, "NO": norway, "PT": portugal}


def main(which: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for short in which or ALL:
        t = ALL[short]()[COLUMNS]
        if t.code.duplicated().any():
            raise ValueError(f"{short}: codes twice {t.code[t.code.duplicated()].tolist()[:9]}")
        t = t.sort_values("code")
        t["litres"] = t.litres.round(2)
        t.to_csv(OUT / f"{short}.csv", index=False)
        good = t.litres.between(20, 1000)
        average = (t.litres * t.people)[good].sum() / t.people[good].sum() if good.any() else np.nan
        print(f"{short}: {len(t)} places, {int(t.litres.notna().sum())} with a number, {int(good.sum())} between 20 and 1,000, "
              f"average {average:.1f} L, people {t.people.sum():,.0f} ({t.people.isna().sum()} without a count), no parent name {t.parent_name.isna().sum()}, "
              f"no name {t.name.isna().sum()}", flush=True)
        print(t.sample(3, random_state=1).to_string(index=False), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
