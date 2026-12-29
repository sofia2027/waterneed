"""One number per country: how much tap water a person uses at home. Run: python tools/countries.py -> build/tables/countries.csv

First choice: the number that the country's own office publishes (OWN, read by hand from the page given there).
Else: water delivered to homes / people connected to the public supply, from Eurostat (env_wat_cat, env_wat_pop, demo_pjan)
or from the United Nations (UNSD/UNEP questionnaire on environment statistics).

A number of Eurostat or the United Nations is used only when it passes these checks:
1 it is about homes: less than 95% of all water that the suppliers deliver (else shops and offices are in it too),
2 it is stable: within 20% of the middle of the three years before it,
3 it isn't more than 15% above all town water per person in the World Bank's data (looked at only where that is 50 L or more),
4 it is recent (2015 or later) and between 50 and 300 litres.
Numbers that fail are written to build/tables/countries_out.csv with the reason.
"""

import itertools
import warnings

import numpy as np
import pandas as pd

import sources

warnings.filterwarnings("ignore", category=UserWarning)
OUT = sources.ROOT / "build" / "tables"
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
BANK = "https://api.worldbank.org/v2/country/all/indicator/"
ISO2 = {"EL": "GR", "UK": "GB"}
OWN = {  # country: litres, year, what it counts, source; read on 29 December 2026
    "CN": (127.0, 2024, "homes", "cn_water"),  # Ministry of Water Resources, China Water Resources Bulletin 2024
    "GB": (136.9, 2025, "homes", "gb_water"),  # Environment Agency, April 2025 to March 2026, England only
    "SG": (142.0, 2024, "homes", "sg_water"),  # PUB, Singapore's national water agency
    "KR": (305.9, 2024, "all", "kr_water"),  # Ministry of Environment, tap water statistics 2024: homes, shops and offices
    "JP": (262.0, 2020, "all", "jp_water"),  # Ministry of Land, Infrastructure, Transport and Tourism: homes, shops and offices, no factories
}


def flat(j: dict) -> pd.DataFrame:
    """A JSON-stat answer as a table."""
    labels = [sorted(j["dimension"][d]["category"]["index"], key=j["dimension"][d]["category"]["index"].get) for d in j["id"]]
    keys = list(itertools.product(*labels))
    values = j["value"].items() if isinstance(j["value"], dict) else enumerate(j["value"])
    return pd.DataFrame([(*keys[int(i)], v) for i, v in values if v is not None], columns=j["id"] + ["value"])


def eurostat() -> pd.DataFrame:
    c = flat(sources.answer("eu/cat", EUROSTAT + "env_wat_cat", {"lang": "en", "sinceTimePeriod": 2010}))
    c = c[c.wat_proc == "PWS"].pivot_table(index=["geo", "time"], columns="nace_r2", values="value")
    p = flat(sources.answer("eu/pop_served", EUROSTAT + "env_wat_pop", {"lang": "en", "sinceTimePeriod": 2010})).set_index(["geo", "time"]).value
    n = flat(sources.answer("eu/people", EUROSTAT + "demo_pjan", {"lang": "en", "sinceTimePeriod": 2010, "sex": "T", "age": "TOTAL"})).set_index(["geo", "time"]).value
    t = pd.DataFrame({"homes": c.EP_HH, "all": c.TOTAL_HH}).dropna(subset="homes")
    t["people"], t["served"] = n, p
    t = t.reset_index().rename(columns={"time": "year"})
    t["served"] = t.sort_values("year").groupby("geo").served.transform(lambda s: s.ffill().bfill())  # the share changes slowly
    t["iso2"], t["source"] = t.geo.replace(ISO2), "eurostat"
    return t.drop(columns="geo")


def nations() -> pd.DataFrame:
    def long(name: str, column: str) -> pd.DataFrame:
        d = pd.read_excel(sources.RAW / name / "file.xlsx", sheet_name="Data", header=None)
        top = next(i for i in range(12) if (pd.to_numeric(d.iloc[i], errors="coerce").between(1990, 2030)).sum() > 8)
        d.columns = [int(x) if str(x).replace(".0", "").isdigit() else f"{str(x).strip()}#{k}" for k, x in enumerate(d.iloc[top])]
        years = [x for x in d.columns if isinstance(x, int)]
        words = [x for x in d.columns if not isinstance(x, int) and d[x].iloc[top + 1:].astype(str).str.fullmatch(r"[A-Z][A-Za-z ,.()'\-ôçéãíüÅ&]{3,}").mean() > 0.5]
        d = d.iloc[top + 1:].rename(columns={words[0]: "country"}).dropna(subset="country")
        d = d.melt(id_vars="country", value_vars=years, var_name="year", value_name=column)
        d[column] = pd.to_numeric(d[column], errors="coerce")
        return d.dropna().set_index(["country", "year"])
    t = long("un_homes", "homes").join(long("un_all", "all")).join(long("un_people", "served"), how="outer").reset_index()
    t["served"] = t.sort_values("year").groupby("country").served.transform(lambda s: s.ffill().bfill())
    return t.dropna(subset="homes")


NAMES = {  # names in the UN tables that the world map writes in another way
    "Bolivia (Plurinational State of)": "BO", "China, Hong Kong Special Administrative Region": "HK", "China, Macao Special Administrative Region": "MO",
    "Côte d'Ivoire": "CI", "Czechia": "CZ", "Iran (Islamic Republic of)": "IR", "Republic of Korea": "KR", "Republic of Moldova": "MD", "Russian Federation": "RU",
    "State of Palestine": "PS", "Syrian Arab Republic": "SY", "Türkiye": "TR", "United Kingdom of Great Britain and Northern Ireland": "GB", "Viet Nam": "VN",
    "North Macedonia": "MK", "Kosovo": "XK", "Cabo Verde": "CV", "Eswatini": "SZ", "Brunei Darussalam": "BN", "Venezuela (Bolivarian Republic of)": "VE",
    "United Republic of Tanzania": "TZ", "Bahamas": "BS", "Gambia": "GM", "Netherlands (Kingdom of the)": "NL", "United States of America": "US",
}


def world() -> pd.DataFrame:
    """Two-letter code, three-letter code and name of every country on the world map."""
    import geopandas as gpd
    w = gpd.read_file(f"/vsizip/{sources.file('world').as_posix()}", ignore_geometry=True)
    w["iso2"] = w.ISO_A2_EH.where(w.ISO_A2_EH != "-99", w.ADM0_A3.map({"KOS": "XK"}))
    return w[w.iso2.notna()].drop_duplicates("iso2")[["iso2", "ADM0_A3", "ISO_A3_EH", "ADMIN", "NAME_EN", "NAME_LONG", "FORMAL_EN"]]


def bank(indicator: str) -> pd.Series:
    j = sources.answer("bank/" + indicator.replace(".", "_"), BANK + indicator, {"format": "json", "per_page": 20000, "date": "2010:2025"})
    d = pd.DataFrame([(r["countryiso3code"], int(r["date"]), r["value"]) for r in j[1]], columns=["iso3", "year", "value"])
    return d[d.iso3 != ""].dropna().sort_values(["iso3", "year"]).set_index(["iso3", "year"]).value


def main() -> None:
    w = world()
    codes = {str(n): c for col in ("FORMAL_EN", "NAME_LONG", "NAME_EN", "ADMIN") for n, c in zip(w[col], w.iso2)} | NAMES
    three = w.set_index("iso2").ISO_A3_EH.replace("-99", "XKX")
    e, u = eurostat(), nations()
    u["iso2"], u["source"] = u.country.map(codes), "un"
    print("UN names without a code:", sorted(u.country[u.iso2.isna()].unique()))
    u = u.dropna(subset="iso2")
    people = bank("SP.POP.TOTL")
    u["people"] = [people.get((three.get(c), y)) for c, y in zip(u.iso2, u.year)]
    d = pd.concat([e.assign(year=e.year.astype(int)), u.assign(year=u.year.astype(int))])[["iso2", "year", "source", "homes", "all", "people", "served"]]
    d["share_known"] = d.served.notna()
    d["litres"] = d.homes * 1e9 / (d.people * d.served.fillna(100) / 100) / 365
    d = d[(d.year >= 2010) & d.litres.notna()]
    town = (bank("ER.H2O.FWDM.ZS") / 100 * bank("ER.H2O.FWTL.K3") * 1e12 / people / 365).dropna().groupby(level=0).last()

    rows = []
    for (iso2, source), g in d.sort_values("year").groupby(["iso2", "source"]):
        last = g.iloc[-1]
        before = g.litres.iloc[-4:-1]
        both = g.dropna(subset="all")
        share = (both.homes / both["all"]).iloc[-1] if len(both) else np.nan
        rows.append(dict(iso2=iso2, source=source, year=last.year, litres=round(last.litres, 1), served=last.served, share=round(share, 2),
                         change=round(last.litres / before.median() - 1, 2) if len(before) and before.median() > 0 else np.nan, years=len(g),
                         town=round(town.get(three.get(iso2), np.nan), 0)))
    r = pd.DataFrame(rows)
    other = r.set_index(["iso2", "source"]).litres
    r["other"] = [other.get((c, "un" if s == "eurostat" else "eurostat")) for c, s in zip(r.iso2, r.source)]

    def why(x) -> str:
        reasons = []
        if x.share >= 0.95:
            reasons.append(f"homes are {x.share:.0%} of all delivered water, so it isn't homes only")
        if x.years > 1 and not abs(x.change) <= 0.2:
            reasons.append(f"{x.change:+.0%} against the years before")
        if x.town >= 50 and x.litres > 1.15 * x.town:
            reasons.append(f"higher than all town water ({x.town:.0f} L)")
        if x.year < 2015:
            reasons.append(f"old ({x.year})")
        if not 50 <= x.litres <= 300:
            reasons.append("not between 50 and 300 L")
        return "; ".join(reasons)
    r["why"] = r.apply(why, axis=1)
    r["name"] = r.iso2.map(w.set_index("iso2").ADMIN)
    r = r.sort_values(["iso2", "source"])  # Eurostat comes first
    r["what"] = "homes"
    own = pd.DataFrame([(c, s, y, l, k) for c, (l, y, k, s) in OWN.items()], columns=["iso2", "source", "year", "litres", "what"])
    own["name"] = own.iso2.map(w.set_index("iso2").ADMIN)
    good = r[(r.why == "") & ~r.iso2.isin(own.iso2)].drop_duplicates("iso2")
    good = pd.concat([good, own]).sort_values("iso2")
    bad = r[~r.iso2.isin(good.iso2)]
    n = people.groupby(level=0).last()
    print(f"people in countries with a number: {n.reindex(good.iso2.map(three)).sum() / 1e9:.2f} billion of {n.reindex(w.ISO_A3_EH).sum() / 1e9:.2f}")
    print("biggest without:", n.reindex([three[c] for c in w.iso2 if c not in set(good.iso2)]).sort_values(ascending=False).head(25).div(1e6).round(0).to_dict())
    OUT.mkdir(parents=True, exist_ok=True)
    good.to_csv(OUT / "countries.csv", index=False)
    bad.to_csv(OUT / "countries_out.csv", index=False)
    pd.set_option("display.width", 250)
    print(len(good), "countries pass"); print(good[["iso2", "name", "litres", "year", "what", "source", "share", "change", "town", "other"]].to_string(index=False))
    print(bad.iso2.nunique(), "countries don't"); print(bad[["iso2", "source", "year", "litres", "why"]].to_string(index=False))


if __name__ == "__main__":
    main()
