"""One list of all places: countries, regions and towns, each with its number, its people and the place it belongs to.

python tools/make_places.py   ->   build/places.csv     (the id of a place is its line number)
"""

import re

import geopandas as gpd
import pandas as pd
from sources import ROOT, file
from tables import comarcas

TABLES = ROOT / "build" / "tables"
LOW, HIGH = 20, 1000  # litres; official numbers outside are doubtful and not used in averages

# What the numbers count: "homes", "small" = homes and small businesses, "all" = all tap water that is delivered.
TOWNS = {  # country: (table, what is counted, source, kind of the region)
    "FR": ("FR", "small", "fr_water", "department"), "IT": ("IT", "all", "it_water", "province"),
    "BR": ("BR", "homes", "br_water", "state"), "US": ("US", "homes", "us_water", "state"),
    "PL": ("PL", "homes", "pl_water", "county"), "ES": ("CT", "homes", "ct_water", "comarca"),
    "DE": ("DE", "small", "de_water", "state"), "NO": ("NO", "homes", "no_water", "county"),
    "PT": ("PT", "all", "pt_water", "region"),
}
REGIONS = {"ES": ("homes", "es_water"), "SE": ("homes", "se_water"), "CA": ("homes", "ca_water"), "MY": ("homes", "my_water")}
SPAIN = {"Andalucía": "AN", "Aragón": "AR", "Asturias": "AS", "Islas Baleares": "IB", "Canary Is.": "CN", "Cantabria": "CB",
         "Castilla y León": "CL", "Castilla-La Mancha": "CM", "Cataluña": "CT", "Valenciana": "VC", "Extremadura": "EX", "Galicia": "GA",
         "Madrid": "MD", "Murcia": "MC", "Foral de Navarra": "NC", "País Vasco": "PV", "La Rioja": "RI", "Ceuta": "CE", "Melilla": "CE"}

# Special areas of the world map that have no code of their own, and the country whose number they get.
SPECIAL = {"SOL": "SO", "CYN": "CY", "CNM": "CY", "WSB": "CY", "ESB": "CY", "USG": "CU"}
SHORT = {"RU": "Russia", "KP": "North Korea", "KR": "South Korea", "LA": "Laos", "CI": "Ivory Coast", "BN": "Brunei", "SZ": "Eswatini",
         "US": "United States", "VA": "Vatican City", "CV": "Cape Verde", "FO": "Faroe Islands", "FK": "Falkland Islands", "MO": "Macau",
         "GS": "South Georgia and the South Sandwich Islands", "WF": "Wallis and Futuna", "MF": "Saint Martin", "BL": "Saint Barthélemy",
         "ST": "São Tomé and Príncipe", "TL": "East Timor", "CN": "China", "CZ": "Czechia", "GM": "Gambia", "FM": "Micronesia",
         "HM": "Heard Island and McDonald Islands"}
ALSO = {  # other names that people use
    "US": "USA|U.S.|U.S.A.|America", "GB": "UK|U.K.|Great Britain|Britain", "NL": "Holland", "TR": "Türkiye", "CD": "DR Congo",
    "IT-058091": "Rome", "IT-015146": "Milan", "IT-063049": "Naples", "IT-001272": "Turin", "IT-048017": "Florence", "IT-027042": "Venice",
    "IT-010025": "Genoa", "IT-028060": "Padua", "IT-020030": "Mantua", "IT-089017": "Syracuse", "IT-080063": "Reggio Calabria",
    "IT-035033": "Reggio Emilia", "PT-1106": "Lisbon", "PT-1312": "Oporto", "PL-1465011": "Warsaw", "PL-1261011": "Cracow",
    "DE-09162": "Munich", "DE-05315": "Cologne", "DE-09564": "Nuremberg", "DE-03241": "Hanover", "DE-06412": "Frankfurt",
    "FR-13055": "Marseilles", "FR-59183": "Dunkirk", "ES-ES-CT": "Catalonia|Catalunya", "ES-ES-AN": "Andalusia", "ES-ES-PV": "Basque Country|Euskadi",
    "ES-ES-NC": "Navarre|Navarra", "ES-ES-IB": "Balearic Islands|Islas Baleares", "ES-ES-CN": "Canary Islands|Islas Canarias",
    "ES-ES-CL": "Castile and León", "ES-ES-VC": "Valencia|Valencian Community|Comunidad Valenciana", "SE-SE-M": "Scania",
    "ES-ES-MD": "Madrid", "ES-ES-AS": "Asturias", "ES-ES-MC": "Murcia", "ES-ES-RI": "Rioja", "ES-ES-CE": "Ceuta|Melilla",
    "MY-MY-10": "Selangor|Kuala Lumpur|Putrajaya",
}


def world() -> gpd.GeoDataFrame:
    """The countries of Natural Earth, one row per country code."""
    g = gpd.read_file(f"/vsizip/{file('world').as_posix()}/ne_10m_admin_0_countries.shp")
    g["code"] = g.ISO_A2_EH.where(g.ISO_A2_EH != "-99", g.ADM0_A3.map(SPECIAL))
    g["code"] = g.code.replace({"PR": "US", "VI": "US"})  # Puerto Rico and the Virgin Islands are in the table of the USA
    # Natural Earth draws who controls the ground. Crimea belongs to Ukraine, as the UN General Assembly says (68/262).
    r = gpd.read_file(f"/vsizip/{file('regions').as_posix()}/ne_10m_admin_1_states_provinces.shp", columns=["name", "adm0_a3"])
    crimea = r[r.name.isin(["Crimea", "Sevastopol"])].assign(code="UA", POP_EST=0)
    if len(crimea) != 2:
        raise SystemExit("Crimea isn't on the map of regions any more")
    return pd.concat([g[g.code.notna()].sort_values("POP_EST", ascending=False), crimea[["code", "POP_EST", "geometry"]]], ignore_index=True)


def world_regions() -> gpd.GeoDataFrame:
    """The regions of the countries whose numbers are given per region, with the codes of the tables."""
    g = gpd.read_file(f"/vsizip/{file('regions').as_posix()}/ne_10m_admin_1_states_provinces.shp",
                      columns=["iso_a2", "iso_3166_2", "name", "region"])
    g = g[g.iso_a2.isin(REGIONS)].reset_index(drop=True)
    g["code"] = g.iso_3166_2.replace({"MY-14": "MY-10", "MY-16": "MY-10"})
    spain = g.iso_a2 == "ES"
    g.loc[spain, "code"] = "ES-" + g.region[spain].map(SPAIN)
    return g


def countries() -> pd.DataFrame:
    g = world()
    first = g.drop_duplicates("code").set_index("code").sort_index()  # the part with most people gives the name
    names = [c for c in ("NAME", "NAME_LONG", "NAME_EN", "ADMIN", "NAME_CIAWF", "ISO_A3_EH", "NAME_DE", "NAME_FR", "NAME_ES", "NAME_IT", "NAME_NL",
                         "NAME_PL", "NAME_PT", "NAME_SV")]
    t = pd.DataFrame({"code": first.index, "name": [SHORT.get(c, n) for c, n in first.NAME_LONG.items()]})
    t["also"] = [ALSO.get(c, "").split("|") + [str(x) for x in first.loc[c, names] if pd.notna(x) and x != "-99"] for c in first.index]
    numbers = pd.read_csv(TABLES / "countries.csv", keep_default_na=False, na_values=[""]).set_index("iso2")
    t["litres"], t["year"], t["what"] = (t.code.map(numbers[c]) for c in ("litres", "year", "what"))
    t["source"] = t.code.map(numbers.source)
    return t.assign(country=t.code, level=0, kind="country", parent_code="")


def regions() -> pd.DataFrame:
    t = pd.read_csv(TABLES / "regions.csv", keep_default_na=False, na_values=[""])
    t["what"], t["source"] = (t.country.map({c: v[i] for c, v in REGIONS.items()}) for i in (0, 1))
    return t.assign(level=1, parent_code=t.country)


def towns() -> pd.DataFrame:
    out = []
    for country, (table, what, source, _) in TOWNS.items():
        t = pd.read_csv(TABLES / f"{table}.csv", dtype={"code": str, "parent": str}, keep_default_na=False, na_values=[""])
        out.append(t.assign(country=country, what=what, source=source, level=2, parent_code=t.parent))
    t = pd.concat(out, ignore_index=True)
    t.loc[~(t.litres > 0), "litres"] = float("nan")  # 0 means that there is no number
    for column in ("name", "parent_name"):
        t[column] = t[column].map(tidy)
    # In Germany a city and the district around it often have the same name.
    german = t.country == "DE"
    t.loc[german, "name"] = t.name[german].str.split(",").str[0]  # "Kiel, Landeshauptstadt"
    base = t.name.str.replace(r" \(.*\)$", "", regex=True)
    cities = set(base[german & (t.kind == "city")])
    around = german & (t.kind == "district") & base.isin(cities)
    t.loc[around, "name"] = "Landkreis " + t.name[around]
    return t


def tidy(name: str) -> str:
    """The name as people write it: without titles, and with its article in front."""
    name = re.sub(r" (od|do) \d{4}$", "", name.strip())  # Poland
    name = re.sub(r"^M\.\s?st\.\s?", "", name)  # the capital city of Warsaw
    behind = re.fullmatch(r"(.*), (el|la|l'|els|les|es|sa|s')", name, re.IGNORECASE)  # Catalonia
    if behind:
        article = behind[2][0].upper() + behind[2][1:]
        return f"{article}{'' if article.endswith(chr(39)) else ' '}{behind[1]}"
    return name


def average(t: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Litres per person of a group of places: the average of all people, not of all towns."""
    good = t[t.litres.between(LOW, HIGH) & (t.people > 0)]
    good = good.assign(water=good.litres * good.people).groupby(by)[["water", "people"]].sum()
    whole = t.groupby(by).agg(people=("people", "sum"), people_year=("people_year", "median"), year=("year", "median"),
                              what=("what", "first"), source=("source", "first"))
    return whole.assign(litres=good.water / good.people)


def places() -> pd.DataFrame:
    a, b, c = countries(), regions(), towns()
    names = c.drop_duplicates(["country", "parent_code"]).set_index(["country", "parent_code"]).parent_name
    groups = average(c, ["country", "parent_code"]).reset_index()
    groups = groups.assign(code=groups.parent_code, name=[names[k] for k in zip(groups.country, groups.parent_code)], level=1,
                           kind=groups.country.map({k: v[3] for k, v in TOWNS.items()}))
    spain = groups.country == "ES"  # these are the comarcas of Catalonia. They have a number, their towns have none.
    groups["parent_code"] = groups.country.where(~spain, "ES-CT")
    own = comarcas()
    own = own[own.year == own.year.max()].set_index("code")
    groups.loc[spain, "litres"], groups.loc[spain, "year"] = groups.code[spain].map(own.litres), own.year.max()
    if groups.litres[spain].isna().any():
        raise SystemExit("a comarca has no number")
    whole = average(pd.concat([c[c.country != "ES"], b]), ["country"])
    a = a.set_index("code", drop=False)
    print("the average of the parts against the one number per country:")
    print(pd.DataFrame({"parts": whole.litres.round(1), "official": a.litres.reindex(whole.index)}).T.to_string())
    for column in ("litres", "year", "what", "source", "people", "people_year"):
        a[column] = whole[column].reindex(a.index).combine_first(a[column]) if column in a else whole[column].reindex(a.index)
    t = pd.concat([a, pd.concat([b, groups]).sort_values(["country", "code"]), c.sort_values(["country", "code"])], ignore_index=True)
    t.insert(0, "id", range(1, len(t) + 1))
    if t.duplicated(["country", "code"]).any():
        raise SystemExit(f"the same code twice: {t[t.duplicated(['country', 'code'], keep=False)].head()}")
    ids = t.set_index(["country", "code"]).id
    t["parent"] = [ids[c, p] if p else 0 for c, p in zip(t.country, t.parent_code)]
    keys = (t.country + "-" + t.code).where(t.level > 0, "")
    more = [x if isinstance(x, list) else [] for x in t["also"]]
    more = [m + ALSO.get(k, "").split("|") for m, k in zip(more, keys)]
    t["also"] = ["|".join(dict.fromkeys(x for x in m if x and x != n)) for m, n in zip(more, t.name)]
    unused = [k for k in ALSO if len(k) > 2 and k not in set(keys)]
    if unused:
        raise SystemExit(f"these places aren't in the list: {unused}")
    t["litres"] = t.litres.round(1).where(lambda x: x > 0)
    for column in ("year", "people", "people_year"):
        t[column] = t[column].round().astype("Int64")
    return t[["id", "parent", "level", "country", "code", "name", "also", "kind", "litres", "year", "what", "source", "people", "people_year"]]


if __name__ == "__main__":
    t = places()
    t.to_csv(ROOT / "build" / "places.csv", index=False)
    print(t.groupby("level").agg(places=("id", "size"), litres=("litres", "count"), people=("people", "count")))
    print("no name:", t[t.name.isna()].groupby("country").size().to_dict(), "| no people:", t[(t.level == 2) & t.people.isna()].groupby("country").size().to_dict())
    print("countries with a number:", int(t[t.level == 0].litres.notna().sum()))
    print("checked names:", t[t.also.ne("") & (t.level > 0)][["country", "code", "name", "also"]].to_string(max_colwidth=60))
