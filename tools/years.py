"""The litres of earlier years, to test how much the number of a town changes. Only used by tools/make_ranges.py.

python tools/years.py [NO PT PL DE CT IT FR16 FR19 FR22 FR24]   ->   build/years/<name>.csv     (code, year, litres, people)
"""

import io
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import sources
from tables import inside, number, plain

OUT = sources.ROOT / "build" / "years"


def norway() -> pd.DataFrame:
    j = sources.answer("no_water/years", "https://data.ssb.no/api/pxwebapi/v2/tables/11787/data",
                       {"lang": "no", "valueCodes[ContentsCode]": "KOSVREGesthushfo0000", "valueCodes[Tid]": "*",
                        "valueCodes[KOKkommuneregion0000]": "*", "outputFormat": "json-stat2"})
    names = [sorted(j["dimension"][d]["category"]["index"], key=j["dimension"][d]["category"]["index"].get) for d in j["id"]]
    t = pd.Series(j["value"], index=pd.MultiIndex.from_product(names, names=j["id"]), dtype=float, name="litres").reset_index()
    t = t.rename(columns={"KOKkommuneregion0000": "code", "Tid": "year"})
    return t[t.code.str.fullmatch(r"\d{4}")][["code", "year", "litres"]]


def portugal() -> pd.DataFrame:
    out = []
    for year in (2022, 2023):
        d = sources.answer(f"pt_water/{year}", "https://www.ine.pt/ine/json_indicador/pindica.jsp",
                           {"op": 2, "varcd": "0013560", "Dim1": f"S7A{year}", "lang": "PT"})[0]["Dados"][str(year)]
        d = pd.DataFrame(d)
        d = d[d.geocod.str.len() == 7]
        out.append(pd.DataFrame({"code": d.geocod.str[-4:], "year": year, "litres": number(d.valor) * 1000 / 365}))
    return pd.concat(out)


def poland() -> pd.DataFrame:
    def page(year: int, p: int) -> dict:
        return sources.answer(f"pl_years/{year}_{p}", "https://bdl.stat.gov.pl/api/v1/data/by-variable/1726312",
                              {"unit-level": 6, "year": year, "page-size": 100, "page": p, "format": "json"})
    out = []
    for year in (2023, 2024):
        first = page(year, 0)
        with ThreadPoolExecutor(3) as pool:
            rest = list(pool.map(lambda p, y=year: page(y, p), range(1, (first["totalRecords"] + 99) // 100)))
        rows = [(u["id"], u["values"][0]["val"]) for j in [first] + rest for u in j["results"] if u["id"][-1] in "123"]
        d = pd.DataFrame(rows, columns=["unit", "value"])
        out.append(pd.DataFrame({"code": d.unit.str[2:4] + d.unit.str[7:9] + d.unit.str[9:12], "year": year, "litres": d.value * 1000 / (366 if year == 2024 else 365)}))
    return pd.concat(out)


def germany() -> pd.DataFrame:
    d = plain(sources.answer("de_water/table", ""))  # loaded by tables.py, with all years
    d = pd.DataFrame(next(iter(d.values())) if isinstance(d, dict) else d)
    return pd.DataFrame({"code": d["Schlüssel"].astype(str).str.zfill(5), "year": number(d.ZeitID), "litres": number(d.Wert)})


def catalonia() -> pd.DataFrame:
    d = pd.DataFrame(sources.answer("ct_water", ""))  # loaded by tables.py, with all years
    d["year"], d["people"], d["m3"] = number(d["any"]), number(d["_01_pob_total"]), number(d["_55_ma_consum_aigua"])
    d = d[d.codi_municipi.str.fullmatch(r"\d{6}") & (d.m3 > 0) & (d.people > 0)]
    days = 365 + (d.year % 4 == 0)
    return pd.DataFrame({"code": d.codi_municipi.str[:5], "year": d.year, "litres": d.m3 * 1000 / d.people / days, "people": d.people})


def italy() -> pd.DataFrame:
    d = sources.answer("it_water/years", "https://esploradati.istat.it/SDMXWS/rest/data/12_60_DF_DCCV_CONSACQUA_2?startPeriod=2012&endPeriod=2018",
                       headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"})
    d = pd.read_csv(io.StringIO(d), dtype=str)
    d = d[(d.DATA_TYPE == "ACQ_EROG") & d.REF_AREA.str.fullmatch(r"\d{6}")]
    count = pd.read_csv(sources.ROOT / "build/tables/IT.csv", dtype={"code": str}, keep_default_na=False, na_values=[""]).set_index("code").people
    people = number(d.REF_AREA.map(count))  # one count for all years: the people change little in six years
    return pd.DataFrame({"code": d.REF_AREA, "year": number(d.TIME_PERIOD), "litres": number(d.OBS_VALUE) * 1e6 / people / 365, "people": people})


def france(year: int) -> pd.DataFrame:
    """One row per water service, not per municipality."""
    name = "fr_services" + ("" if year == 2024 else str(year)[2:])
    s = pd.read_excel(inside(name, r"\.xls"), sheet_name="Entités de gestion")
    key = [c for c in s.columns if "SISPEA de l" in str(c) and "gestion" in str(c)][0]
    s = pd.DataFrame({"code": s[key], "year": year, "m3": number(s["VP.063"]), "people": number(s["D101.0"])}).drop_duplicates("code")
    s = s[(s.m3 > 0) & (s.people > 0)]
    return s.assign(litres=s.m3 * 1000 / s.people / 365)[["code", "year", "litres", "people"]]


ALL = {"NO": norway, "PT": portugal, "PL": poland, "DE": germany, "CT": catalonia, "IT": italy,
       **{f"FR{y - 2000}": (lambda y=y: france(y)) for y in (2016, 2019, 2022, 2024)}}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or ALL:
        t = ALL[name]()
        t = t[t.litres > 0]
        t.to_csv(OUT / f"{name}.csv", index=False)
        print(name, len(t), t.groupby("year").litres.agg(["size", "median"]).round(0).astype(int).T.to_dict(), flush=True)
