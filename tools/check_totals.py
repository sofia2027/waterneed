"""Compares the averages of whole countries and regions with the numbers that the offices publish for them.

python tools/check_totals.py

The library adds up the towns: litres x people, divided by all people. The offices know the real total.
"""

import io
import json
import re
import sys
import zipfile

import numpy as np
import pandas as pd
from sources import RAW, ROOT, answer, file

sys.path.insert(0, str(ROOT / "src"))
import waterneed as wn  # noqa: E402

BDL = "https://bdl.stat.gov.pl/api/v1/data/by-variable/1726312"


def norway():
    j = answer("no_water", "")
    a = j["dimension"]["KOKkommuneregion0000"]["category"]["index"]
    value = {k: j["value"][i] for k, i in a.items()}
    return value["EAK"], {k[3:]: v for k, v in value.items() if k.startswith("EKA") and v}, lambda c: c[:2]


def portugal():
    d = {x["geocod"]: float(x["valor"]) * 1000 / 365 for x in answer("pt_water", "")[0]["Dados"]["2023"] if "valor" in x}
    return d["PT"], {k: v for k, v in d.items() if len(k) == 3}, None


def poland():
    def level(n):
        j = answer(f"pl_check/{n}", BDL, {"unit-level": n, "year": 2025, "page-size": 100, "format": "json"})
        return {x["id"][2:4]: x["values"][0]["val"] * 1000 / 365 for x in j["results"]}
    return level(0)["00"], level(2), lambda c: c[:2]


def brazil():
    with zipfile.ZipFile(file("br_water")) as pack:
        name = next(n for n in pack.namelist() if n.endswith("SINISA_AGUA_Indicadores_UF_MR_BR_2025.xlsx"))
        d = pd.read_excel(io.BytesIO(pack.read(name)), sheet_name=0, header=11)
    d.columns = [str(c).strip() for c in d.columns]
    d = d.set_index("Sigla").IAG2007
    states = {s["sigla"]: str(s["id"]) for s in answer("br_states", "")}
    return d["BR"], {states[k]: v for k, v in d.items() if k in states}, lambda c: c[:2]


def usa():
    w = pd.read_csv(file("us_water"), skiprows=1, dtype=str)
    water, people = (pd.to_numeric(w[c], errors="coerce") for c in ("DO-PSDel", "PS-TOPop"))
    state = pd.DataFrame({"water": water, "people": people}).groupby(w.STATEFIPS).sum()
    whole = state.sum()
    return whole.water * 1e3 * 3.785411784 / whole.people, (state.water * 1e3 * 3.785411784 / state.people).to_dict(), lambda c: c[:2]


def italy():
    d = pd.read_csv(io.StringIO(answer("it_water", "")), dtype=str)
    d = d[d.DATA_TYPE == "ACQ_EROG"].set_index("REF_AREA").OBS_VALUE.astype(float)
    with zipfile.ZipFile(file("it_people19")) as pack:
        p = pd.read_csv(pack.open(next(n for n in pack.namelist() if n.endswith(".csv"))), sep=";", skiprows=1, dtype={"Età": str}, keep_default_na=False)
    return d["IT"] * 1e6 / 365 / p[p["Età"] == "999"].Totale.astype(float).sum(), {}, None


def france():
    s = pd.read_csv(ROOT / "build" / "tables" / "fr_services.csv").drop_duplicates("service")
    m3, served = (pd.to_numeric(s[c], errors="coerce") for c in ("m3", "served"))
    good = (m3 > 0) & (served > 0)
    return m3[good].sum() * 1000 / 366 / served[good].sum(), {}, None


FIXED = {  # numbers from the pages of the offices
    "DE": 126,   # Destatis, 2022
    "ES": 128,   # INE, 2024
    "CA": 205,   # Statistics Canada, 2024
}


def average(t: pd.DataFrame) -> float:
    good = t.used.notna() & t.people.notna()
    return np.average(t.used[good], weights=t.people[good].astype(float))


if __name__ == "__main__":
    rows = []
    for country, look in {"PL": poland, "NO": norway, "PT": portugal, "BR": brazil, "US": usa, "IT": italy, "FR": france}.items():
        official, regions, key = look()
        t = wn.per_person(country)
        t = t[t.region.notna()]
        row = {"country": country, "official": round(official, 1), "library": round(average(t), 1)}
        if regions:
            if key is None:  # Portugal: the region is part of the long code
                raw = json.loads((RAW / "pt_people" / "pt_people.json").read_text(encoding="utf-8"))[0]["Dados"]["2025"]
                group = t.code.map({x["geocod"][-4:]: x["geocod"][:3] for x in raw if len(x["geocod"]) == 7})
            else:
                group = t.code.map(key)
            mine = pd.Series({g: average(x) for g, x in t.groupby(group)})
            both = pd.DataFrame({"mine": mine, "official": pd.Series(regions, dtype=float)}).dropna()
            off = (both.mine / both.official - 1) * 100
            row |= {"regions": len(both), "typical": off.abs().median(), "largest": off.abs().max(), "where": re.sub(r"\s+", " ", str(off.abs().idxmax()))}
        rows.append(row)
    for country, official in FIXED.items():
        rows.append({"country": country, "official": official, "library": round(average(wn.per_person(country)), 1)})
    out = pd.DataFrame(rows)
    out.insert(3, "off_%", ((out.library / out.official - 1) * 100).round(1))
    print(out.round(1).to_string(index=False))
