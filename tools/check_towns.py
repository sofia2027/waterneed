"""Compares 20 random towns per country in the library with the official source, read again in another way.

python tools/check_towns.py [seed]

Poland, Norway, Portugal, Italy: the statistics office is asked again, for exactly these towns.
Brazil and the USA: the litres are worked out from the volume and the people served, not taken from the finished column
(the USA rounds that column to whole gallons, so differences up to 1.9 litres are normal).
France: the volume and the people served of each water service, read cell by cell. Germany: the raw answer, by code.
"""

import csv
import io
import json
import os
import re
import sys
import threading
import time
import warnings
import zipfile

import openpyxl
import pandas as pd
import xlrd
from sources import RAW, ROOT, WEB, answer, file

sys.path.insert(0, str(ROOT / "src"))
import waterneed as wn  # noqa: E402

MANY = 20
warnings.filterwarnings("ignore", message=".*default style.*")
OFFICE = {"PL": "https://bdl.stat.gov.pl/api/v1/", "NO": "https://data.ssb.no/api/", "PT": "https://www.ine.pt/ine/json_indicador/pindica.jsp",
          "IT": "https://esploradati.istat.it/SDMXWS/rest/data/",
          "BR": "https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2025/variaveis/9324"}


def get(url: str, **params):
    call = WEB.get(url, params=params, timeout=30)
    call.raise_for_status()
    return call.json()


def poland(codes):
    units = {}
    for path in (RAW / "pl_data").glob("1726312_*.json"):
        for u in json.loads(path.read_text(encoding="utf-8"))["results"]:
            units[u["id"][2:4] + u["id"][7:12]] = u["id"]  # the last letter is the kind: 1, 2 or 3
    for code in codes:
        j = get(OFFICE["PL"] + f"data/by-unit/{units[code]}", **{"var-id": [1726312, 72305], "year": 2025, "format": "json"})
        value = {x["id"]: x["values"][0]["val"] for x in j["results"]}
        yield code, value.get(1726312, 0) / 365 * 1000, value[72305]


def norway(codes):
    j = get(OFFICE["NO"] + "pxwebapi/v2/tables/11787/data", **{"lang": "no", "valueCodes[ContentsCode]": "KOSVREGesthushfo0000", "valueCodes[Tid]": "2025",
                                                                "valueCodes[KOKkommuneregion0000]": ",".join(codes), "outputFormat": "json-stat2"})
    place = j["dimension"]["KOKkommuneregion0000"]["category"]["index"]
    q = {"query": [{"code": "Region", "selection": {"filter": "item", "values": codes}}, {"code": "Tid", "selection": {"filter": "item", "values": ["2026"]}}],
         "response": {"format": "json-stat2"}}
    p = WEB.post(OFFICE["NO"] + "v0/en/table/07459", json=q, timeout=30).json()
    where = p["dimension"]["Region"]["category"]["index"]
    for code in codes:
        yield code, j["value"][place[code]], p["value"][where[code]]


def portugal(codes):
    raw = json.loads((RAW / "pt_people" / "pt_people.json").read_text(encoding="utf-8"))[0]["Dados"]["2025"]
    long = {x["geocod"][-4:]: x["geocod"] for x in raw if len(x["geocod"]) == 7}
    for code in codes:
        w = get(OFFICE["PT"], op=2, varcd="0013560", Dim1="S7A2023", Dim2=long[code], lang="PT")[0]["Dados"]["2023"][0]
        p = get(OFFICE["PT"], op=2, varcd="0012918", Dim1="S7A2025", Dim2=long[code], Dim3="T", Dim4="T", lang="PT")[0]["Dados"]["2025"][0]
        yield code, float(w["valor"]) / 365 * 1000 if "valor" in w else 0, float(p["valor"])


def italy(codes):
    url = OFFICE["IT"] + f"12_60_DF_DCCV_CONSACQUA_2/A.{'+'.join(codes)}.ACQ_EROG?startPeriod=2018&endPeriod=2018"
    call = WEB.get(url, headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}, timeout=50)
    water = {r["REF_AREA"]: float(r["OBS_VALUE"]) for r in csv.DictReader(io.StringIO(call.text)) if r["OBS_VALUE"]}
    with zipfile.ZipFile(file("it_people19")) as pack:
        lines = pack.read(next(n for n in pack.namelist() if n.endswith(".csv"))).decode("utf-8-sig").splitlines()[1:]
    people = dict.fromkeys(codes, 0)
    for r in csv.DictReader(lines, delimiter=";"):
        if r["Codice comune"] in people and r["Età"] != "999":  # all ages one by one, without the row that adds them up
            people[r["Codice comune"]] += int(r["Totale"])
    for code in codes:
        yield code, water.get(code, 0) * 1_000_000 / 365 / people[code], None


def brazil(codes):
    with zipfile.ZipFile(file("br_water")) as pack:
        name = next(n for n in pack.namelist() if re.search(r"Gestão Técnica de Água_Base Municipal_2025", n))
        sheet = openpyxl.load_workbook(io.BytesIO(pack.read(name)), read_only=True).worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        head = next(r for r in rows if r and any(str(x).strip() == "GTA1209" for x in r if x))
        at = {str(x).strip(): i for i, x in enumerate(head) if x}
        key = next(i for x, i in at.items() if "ibge" in x.lower())
        found = {}
        for r in rows:
            code = str(r[key]).split(".")[0]
            if code in codes:
                found[code] = [float(r[at[k]] or 0) for k in ("GTA1209", "GTA0001", "GTA0002")]
    people = get(OFFICE["BR"], localidades="N6[" + ",".join(codes) + "]")[0]["resultados"][0]["series"]
    people = {s["localidade"]["id"]: float(s["serie"]["2025"]) for s in people}
    for code in codes:
        water, town, country = found.get(code, (0, 0, 0))  # 1,000 m³ a year, people served in the town and around it
        yield code, water / 365 / (town + country) * 1e6 if town + country else None, people[code]


def usa(codes):
    for r in csv.DictReader(file("us_water").read_text(encoding="utf-8-sig").splitlines()[1:]):
        if r["FIPS"] in codes:
            served, gallons = float(r["PS-TOPop"]) * 1000, float(r["DO-PSDel"]) * 1e6
            yield r["FIPS"], gallons * 3.785411784 / served if served else 0, None


def france(codes):
    members = openpyxl.load_workbook(io.BytesIO(unzip("fr_members")), read_only=True).worksheets[0].iter_rows(values_only=True)
    head = list(next(members))
    town, service = head.index("Code INSEE de la commune adhérente"), head.index("Identifiant SISPEA de l'entité de gestion à laquelle la commune adhère")
    serves, of = head.index("Distribution"), {}
    for r in members:
        code = f"{r[town]:05.0f}" if isinstance(r[town], float) else str(r[town])  # letters in Corsica: 2A004
        if code in codes and r[serves] == "Oui":
            of.setdefault(code, set()).add(int(r[service]))
    sheet = xlrd.open_workbook(file_contents=unzip("fr_services"), on_demand=True).sheet_by_name("Entités de gestion")
    head = sheet.row_values(0)
    key, m3, served = (head.index(x) for x in ("Id SISPEA de l'entité de gestion", "VP.063", "D101.0"))
    values = {int(sheet.cell_value(i, key)): (sheet.cell_value(i, m3), sheet.cell_value(i, served)) for i in range(1, sheet.nrows)}
    for code in codes:
        both = [values[s] for s in of.get(code, ()) if s in values and all(isinstance(x, float) and x > 0 for x in values[s])]
        yield code, sum(a for a, _ in both) * 1000 / 366 / sum(b for _, b in both) if both else 0, None


def unzip(name):
    with zipfile.ZipFile(file(name)) as pack:
        return pack.read(max(pack.infolist(), key=lambda i: i.file_size))


def germany(codes):
    d = answer("de_water/table", "")
    d = json.loads(d) if isinstance(d, str) else d
    for x in next(iter(d.values())) if isinstance(d, dict) else d:
        if str(x["Schlüssel"]).zfill(5) in codes and str(x["ZeitID"]) == "2022":
            yield str(x["Schlüssel"]).zfill(5), float(x["Wert"]), None


ALL = {"PL": poland, "NO": norway, "PT": portugal, "IT": italy, "BR": brazil, "US": usa, "FR": france, "DE": germany}


def check(short, look, seed, out):
    try:
        mine = wn.per_person(short)
        mine = mine[mine.region.notna()].sample(MANY, random_state=seed).set_index("code")
        rows = []
        for code, litres, people in look(mine.index.tolist()):
            m = mine.loc[code]
            rows.append({"country": short, "code": code, "name": m["name"], "library": m.litres, "source": round(litres, 1) if litres else None,
                         "people": m.people, "people_source": people})
        out[short] = pd.DataFrame(rows)
    except Exception as problem:
        out[short] = f"{type(problem).__name__}: {str(problem)[:300]}"


if __name__ == "__main__":
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    out = {}
    helpers = [threading.Thread(target=check, args=(c, f, seed, out), daemon=True) for c, f in ALL.items()]
    end = time.time() + 52
    for h in helpers:
        h.start()
    for h in helpers:
        h.join(max(end - time.time(), 0))
    for c in ALL:
        t = out.get(c, "no answer in time")
        if isinstance(t, str):
            print(f"{c}: {t}")
            continue
        both = t.library.notna() & t.source.notna()
        off = (t.library - t.source).abs()[both]
        only = t[t.library.notna() != t.source.notna()]
        counted = t.people_source.notna()
        print(f"{c}: {len(t)} towns, {both.sum()} with a number in both, largest difference {off.max():.1f} L, number in only one: {len(only)}, "
              f"counts compared {counted.sum()}, different {(t.people - t.people_source.astype(float)).abs()[counted].gt(0).sum()}; "
              + ", ".join(f"{r.name} {r.library}" for r in t[both].head(3).itertuples(index=False)))
        wrong = t[off.reindex(t.index).gt(2 if c == "US" else 0.15) | t.index.isin(only.index)]
        if len(wrong):
            print(wrong.to_string(index=False))
    sys.stdout.flush()
    os._exit(0)
