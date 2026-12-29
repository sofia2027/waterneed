"""Countries that publish litres for regions only. Run: python tools/regions.py -> build/tables/regions.csv

Spain (outside Catalonia), Sweden, Canada and Malaysia. Columns as in tables.py, plus country.
"""

import html
import io
import json
import re
import zipfile

import pandas as pd

import sources
from countries import flat
from tables import COLUMNS, OUT, number

SPAIN = {  # name of the statistics office: code
    "Andalucía": "ES-AN", "Aragón": "ES-AR", "Asturias, Principado de": "ES-AS", "Balears, Illes": "ES-IB", "Canarias": "ES-CN",
    "Cantabria": "ES-CB", "Castilla y León": "ES-CL", "Castilla-La Mancha": "ES-CM", "Castilla - La Mancha": "ES-CM", "Cataluña": "ES-CT",
    "Comunitat Valenciana": "ES-VC", "Extremadura": "ES-EX", "Galicia": "ES-GA", "Madrid, Comunidad de": "ES-MD", "Murcia, Región de": "ES-MC",
    "Navarra, Comunidad Foral de": "ES-NC", "País Vasco": "ES-PV", "Rioja, La": "ES-RI", "Ceuta y Melilla": "ES-CE", "Ceuta": "ES-CE", "Melilla": "ES-CE",
}


def spain() -> pd.DataFrame:
    """Homes, per resident, 2024."""
    page = sources.answer("es_water", "https://ine.es/dyngs/Prensa/ESSA2024.htm")
    cell = html.unescape(re.search(r'<textarea[^>]*"tabla4_data"[^>]*>(.*?)</textarea>', page, re.S).group(1))
    j = json.loads(cell)
    if j["category"][:2] != ["Año 2024", "Variación bienal (en %)"]:
        raise ValueError(f"Spain: the table has changed: {j['category'][:3]}")
    names, first = j["category"][2:], j["data"][::2]  # litres and their change take turns
    litres = dict(zip(names, map(float, first)))
    p = sources.answer("es_people", "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/56940", {"nult": 1, "tv": ["356:15668", "18:451"]})
    people, year = {}, set()
    for s in p:
        name = next((n for n in s["Nombre"].split(". ") if n in SPAIN), None)  # the order of the words changes
        if name:
            people[SPAIN[name]] = people.get(SPAIN[name], 0) + s["Data"][0]["Valor"]
            year.add(s["Data"][0]["Anyo"])
    t = pd.DataFrame({"name": [n for n in names if n in SPAIN]})
    t["code"] = t.name.map(SPAIN)
    t["litres"], t["year"], t["people"], t["people_year"], t["kind"] = t.name.map(litres), 2024, t.code.map(people), max(year), "region"
    t["name"] = t.name.str.replace(r"^(.*), (.*)$", lambda m: f"{m[2]} {m[1]}", regex=True)
    if len(people) != 18:
        raise ValueError(f"Spain: counts of {len(people)} regions: {people}")
    print("Spain, whole country:", litres["Consumo medio nacional"], "L; counts of", year)
    return t


def sweden() -> pd.DataFrame:
    """Homes with public water and own wells, holiday homes included, per resident, 2020 (366 days)."""
    root = "https://statistikdatabasen.scb.se/api/v2/tables/"
    w = flat(sources.answer("se_water", root + "TAB4883/data", {
        "lang": "en", "valueCodes[Region]": "*", "valueCodes[VattenforsTyp]": "*", "valueCodes[ContentsCode]": "000001TA", "valueCodes[Tid]": "2020", "outputFormat": "json-stat2"}))
    water = w[w.VattenforsTyp == "HTOT"].set_index("Region").value  # 1,000 m³ a year

    def people(year: int, name: str) -> tuple[pd.Series, dict]:
        j = sources.answer(name, root + "TAB638/data", {"lang": "en", "valueCodes[Region]": "*", "valueCodes[ContentsCode]": "BE0101N1", "valueCodes[Tid]": str(year), "outputFormat": "json-stat2"})
        return flat(j).set_index("Region").value, j["dimension"]["Region"]["category"]["label"]
    then, _ = people(2020, "se_people")
    now, labels = people(2024, "se_people24")
    letters = dict(zip("01 03 04 05 06 07 08 09 10 12 13 14 17 18 19 20 21 22 23 24 25".split(), "AB C D E F G H I K M N O S T U W X Y Z AC BD".split()))
    t = pd.DataFrame({"key": [k for k in letters]})
    t["code"], t["name"] = "SE-" + t.key.map(letters), t.key.map(labels)
    t["litres"], t["year"] = t.key.map(water) * 1e6 / t.key.map(then) / 366, 2020
    t["people"], t["people_year"], t["kind"] = t.key.map(now), 2024, "county"
    print("Sweden, whole country:", round(water["00"] * 1e6 / then["00"] / 366, 1), "L")
    return t


def canada() -> pd.DataFrame:
    """Homes, per person served, 2024."""
    with zipfile.ZipFile(sources.file("ca_water")) as pack:
        d = pd.read_csv(pack.open(next(n for n in pack.namelist() if "Meta" not in n)), encoding="utf-8-sig")
    d = d[(d.REF_DATE == 2024) & d["Characteristics of potable water use"].str.startswith("Average daily residential")].set_index("GEO").VALUE
    order = ["Newfoundland and Labrador", "Prince Edward Island", "Nova Scotia", "New Brunswick", "Quebec", "Ontario", "Manitoba", "Saskatchewan", "Alberta",
             "British Columbia", "Yukon", None, "Northwest Territories", "Nunavut"]  # the order of table 17-10-0009, after Canada
    short = dict(zip(filter(None, order), "NL PE NS NB QC ON MB SK AB BC YT NT NU".split()))
    j = sources.answer("ca_people", "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromCubePidCoordAndLatestNPeriods",
                       send=[{"productId": 17100009, "coordinate": f"{i}.0.0.0.0.0.0.0.0.0", "latestN": 1} for i in range(1, 16)])
    people = {int(x["object"]["coordinate"].split(".")[0]): x["object"]["vectorDataPoint"][0]["value"] for x in j if x["status"] == "SUCCESS"}
    t = pd.DataFrame({"name": list(short)})
    t["code"] = "CA-" + t.name.map(short)
    t["litres"], t["year"] = t.name.map(d), 2024
    t["people"], t["people_year"], t["kind"] = t.name.map({n: people[k] for k, n in enumerate(order, 2) if n}), 2026, "province"
    print("Canada, whole country:", d["Canada"], "L; people add up to", t.people.sum(), "of", people[1])
    return t


def malaysia() -> pd.DataFrame:
    """Homes, per resident, 2024. Selangor's water includes Kuala Lumpur and Putrajaya."""
    w = pd.DataFrame(sources.answer("my_water", "https://api.data.gov.my/data-catalogue", {"id": "water_consumption", "limit": 5000}))
    w = w[(w.date == "2024-01-01") & (w.sector == "domestic")].set_index("state").value  # million litres a day
    p = pd.read_csv(sources.file("my_people"))
    p = p[(p.sex == "both") & (p.age == "overall") & (p.ethnicity == "overall")].pivot_table(index="state", columns="date", values="population") * 1000
    p.loc["Selangor"] += p.loc["W.P. Kuala Lumpur"] + p.loc["W.P. Putrajaya"]
    codes = {"Johor": "01", "Kedah": "02", "Kelantan": "03", "Melaka": "04", "Negeri Sembilan": "05", "Pahang": "06", "Pulau Pinang": "07", "Perak": "08", "Perlis": "09",
             "Selangor": "10", "Terengganu": "11", "Sabah": "12", "Sarawak": "13", "W.P. Labuan": "15"}
    t = pd.DataFrame({"key": list(codes)})
    t["code"], t["name"] = "MY-" + t.key.map(codes), t.key.replace({"Selangor": "Selangor, Kuala Lumpur and Putrajaya", "W.P. Labuan": "Labuan"})
    t["litres"], t["year"] = t.key.map(w) * 1e6 / t.key.map(p["2024-01-01"]), 2024
    t["people"], t["people_year"], t["kind"] = t.key.map(p["2026-01-01"]), 2026, "state"
    print("Malaysia, whole country:", round(w["Malaysia"] * 1e6 / p.drop(["W.P. Kuala Lumpur", "W.P. Putrajaya"])["2024-01-01"].sum(), 1), "L")
    return t


if __name__ == "__main__":
    parts = []
    for country, make in {"ES": spain, "SE": sweden, "CA": canada, "MY": malaysia}.items():
        parts.append(make().assign(country=country, parent="", parent_name=""))
    t = pd.concat(parts)
    t["litres"] = number(t.litres).round(2)
    t[["country"] + COLUMNS].to_csv(OUT / "regions.csv", index=False)
    print(t[["country", "code", "name", "litres", "year", "people", "people_year"]].to_string(index=False))
