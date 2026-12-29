"""The table of countries, regions and towns: their names, their people and their litres per person."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from difflib import get_close_matches
from functools import cache, lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

FILE = Path(__file__).parent / "data" / "places.csv.xz"
LOW, HIGH = 20, 1000  # litres per person per day. Official numbers outside are doubtful and aren't used.
COUNTRY, REGION, TOWN = 0, 1, 2  # the levels
_LETTERS = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ð": "d", "þ": "th", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i"})
_KIND = re.compile(r"^(city borough of|powiat m st|powiat m|powiat|landkreis|region|stadteregion|regionalverband|municipality of) "
                   r"| (county|parish|municipio|borough|census area|city and borough|municipality|city)$")
_ARTICLE = re.compile(r"^(la|le|les|l|el|els|es|sa|s|las|los) ")
_FILE = re.compile(r"\.(geojson|json|shp|gpkg|kml|gml|zip)\s*$", re.IGNORECASE)
_PART_OF = {"england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom", "northern ireland": "United Kingdom",
            "puerto rico": "United States", "us virgin islands": "United States", "virgin islands": "United States",
            "united states virgin islands": "United States"}


class PlaceError(ValueError):
    """A place that isn't in the table, or a name that several places have."""


def _key(text: str) -> str:
    """A name in the form in which names are compared: without capitals, accents and signs."""
    text = unicodedata.normalize("NFKD", text.casefold().translate(_LETTERS))
    return " ".join(re.sub(r"[^\w]+", " ", "".join(c for c in text if not unicodedata.combining(c))).split())


def _short(text: str) -> str:
    return text if len(text) <= 60 else text[:59] + "…"


@lru_cache(maxsize=1)
def table() -> pd.DataFrame:
    """All places. The index is the id that the grid of squares uses; ``parent`` is the id of the place around it.

    ``litres`` is the official number, ``used`` the number that counts (own, else region, else country),
    ``basis`` the place that this number belongs to, and ``step`` says which of the three it is.
    """
    t = pd.read_csv(FILE, dtype={"code": str}, keep_default_na=False, na_values=[""])  # a town is called "None", a country has the code "NA"
    t.index = pd.RangeIndex(1, len(t) + 1, name="id")
    t["also"] = t["also"].fillna("")
    parent, level = t.parent.to_numpy(), t.level.to_numpy()
    good = np.r_[np.nan, t.litres.where(t.litres.between(LOW, HIGH))]  # position 0 = no place
    up = np.r_[0, parent]
    basis = np.arange(len(up))
    for _ in range(3):  # town, comarca, Catalonia, Spain
        basis = np.where(np.isnan(good[basis]) & (up[basis] > 0), up[basis], basis)
    basis = np.where(np.isnan(good[basis]), 0, basis)[1:]
    own = basis == t.index
    t["used"], t["basis"] = good[basis], basis
    levels = np.r_[-1, level][basis]
    t["step"] = np.select([basis == 0, own, levels == REGION], ["none", "own", "region"], "country")
    return t


@lru_cache(maxsize=1)
def _countries() -> dict[str, str]:
    t = table()
    t = t[t.level == COUNTRY]
    out = {}
    for texts in (zip(t.code, t["also"]), zip(t.code, t.name), zip(t.code, t.code)):  # the code wins, then the name
        for code, text in texts:
            out.update({_key(x): code for x in text.split("|") if x})
    return out


def which_country(text: str) -> str:
    """The two-letter code of a country, from its name in English and some other languages, or from its code."""
    if not isinstance(text, str) or not text.strip():
        raise PlaceError(f'country has to be the name or the code of a country, such as "Poland" or "PL", not {text!r}.')
    names, key = _countries(), _key(text)
    if key in names:
        return names[key]
    if key in _PART_OF:
        whole = _PART_OF[key]
        more = "Its number is the one of England." if whole == "United Kingdom" else f'Its places are in this list: need("{text}", country="{whole}").'
        raise PlaceError(f'waterneed has "{text}" as a part of a country. Please use country="{whole}". {more}')
    near = [names[k] for k in get_close_matches(key, names, 3, 0.75)]
    hint = f" Did you mean {_or(list(dict.fromkeys(country_name(c) for c in near)))}?" if near else ""
    raise PlaceError(f'"{_short(text)}" isn\'t a country that waterneed knows.{hint}')


@cache
def country_name(code: str) -> str:
    t = table()
    return t.name[(t.level == COUNTRY) & (t.country == code)].iloc[0]


def the(country: str) -> str:
    """The name of a country as it stands in a sentence: "Poland", but "the United States"."""
    name = country_name(country)
    needs = name.startswith(("United ", "Republic ", "Democratic ", "Central ")) or name.endswith("Islands") or name in (
        "Netherlands", "Philippines", "Maldives", "Bahamas", "Comoros", "Seychelles", "Gambia", "Dominican Republic")
    return f"the {name}" if needs else name


def _or(words: list[str]) -> str:
    return " or ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


@cache
def _names(country: str | None) -> tuple[dict, dict]:
    """Two lists of names of the regions and towns: exact ones, and ones without words such as "County" or "La"."""
    t = table()
    t = t[(t.level > COUNTRY) & ((t.country == country) | (country is None))]
    exact, loose = {}, {}
    for i, name, also in zip(t.index, t.name, t["also"]):
        full = {_key(x) for x in (name, *name.split("/"), *name.split(" - "), *also.split("|")) if x}
        for key in full:
            exact.setdefault(key, []).append(i)
        short = {_key(re.sub(r"\(.*?\)", "", name))}
        short |= {_KIND.sub("", key) for key in full | short}
        short |= {_ARTICLE.sub("", key) for key in short}
        for key in short - full - {""}:
            loose.setdefault(key, []).append(i)
    return exact, loose


def _match(name: str, country: str | None, region: str | None) -> tuple[list[int], list[int]]:
    exact, loose = (found.get(_key(name), []) for found in _names(country))
    if region is not None:
        exact, loose = ([i for i in found if _inside(i, region)] for found in (exact, loose))
    return exact, loose


def _inside(place: int, region: str) -> bool:
    """Is this place in a region with this name?"""
    t, key = table(), _key(region)
    while place := int(t.parent[place]):
        name = _key(t.name[place])
        if t.level[place] == REGION and key in (name, _KIND.sub("", name), *map(_key, t["also"][place].split("|"))):
            return True
    return False


def _similar(name: str, country: str | None) -> list[int]:
    """The places with all words of this name in their own, large ones first, or else those with nearly the same name."""
    lists, words = _names(country), set(_key(name).split())
    found = {i for names in lists for key, ids in names.items() if words <= set(key.split()) for i in ids}
    if found:
        return table().people[list(found)].sort_values(ascending=False).index.tolist()
    keys = get_close_matches(_key(name), [*lists[0], *lists[1]], 5, 0.8)
    return list(dict.fromkeys(i for key in keys for names in lists for i in names.get(key, [])))


def pick(name: str | None = None, country: str | None = None, *, region: str | None = None, code: str | None = None, first: int = TOWN) -> int:
    """The id of one place. A name that several places have is never guessed: the error lists them.

    If a town and a region have the same name, ``first`` says which of the two is meant.
    """
    t = table()
    where = which_country(country) if country is not None else None
    if code is not None:
        rows = t.index[(t.code == str(code)) & (t.level > COUNTRY) & ((t.country == where) | (where is None))]
        if len(rows) == 1:
            return int(rows[0])
        if len(rows):
            raise PlaceError(f'The code "{code}" exists in {_or([the(c) for c in t.country[rows]])}. Please add the country.')
        raise PlaceError(f'There is no place with the code "{code}"' + (f" in {the(where)}." if where else "."))
    if name is None:
        if where is None:
            raise PlaceError("Which place? Give a name, a country, a box or a shape.")
        return int(t.index[(t.level == COUNTRY) & (t.country == where)][0])
    if not isinstance(name, str) or not _key(name):
        raise PlaceError(f"The name of a place has to be a text, not {name!r}.")
    if _FILE.search(name):
        raise PlaceError(f'waterneed opens no files. Read yours with geopandas first: need(geopandas.read_file("{name}"))')
    if name.lstrip().startswith("{"):
        raise PlaceError("This is a text with GeoJSON. Read it first: need(json.loads(text))")
    if where is None and region is None and (_key(name) in _countries() or _PART_OF.get(_key(name)) == "United Kingdom"):
        return pick(country=name)
    exact, loose = _match(name, where, region)
    if not exact and not loose and "," in name:  # "Zakopane, Poland" or "Los Angeles, California"
        rest, last = (part.strip() for part in name.rsplit(",", 1))
        of = _countries().get(_key(last), last if _key(last) in _PART_OF else None)
        if of and where in (None, of):
            return pick(rest, of, region=region, first=first)
        if region is None:
            return pick(rest, country, region=last, first=first)
    if where is None and not exact and len(loose) == 1:
        exact = loose
    for found in (exact, loose if where else []):
        for level in (first, REGION if first == TOWN else TOWN):
            here = [i for i in found if t.level[i] == level]
            if len(here) == 1:
                return here[0]
            if here:
                raise PlaceError(_several(name, where, here))
    raise PlaceError(_unknown(name, where, region, loose))


def _several(name: str, country: str | None, found: list[int]) -> str:
    t = table()
    rows = t.loc[found].sort_values("people", ascending=False)
    lines = [f'  code="{r.code}"  {r.name_}, {r.kind}, {t.name[r.parent]}{"" if country else ", " + country_name(r.country)}'
             + (f", {r.people:,.0f} people" if r.people == r.people else "") for r in rows.rename(columns={"name": "name_"}).head(12).itertuples()]
    if len(rows) > 12:
        lines.append(f'  … and {len(rows) - 12} more: find("{name}"' + (f', "{country_name(country)}")' if country else ")"))
    first = rows.iloc[0]
    return "\n".join([f'{len(rows)} places have the name "{name}"' + (f" in {the(country)}:" if country else ":"), *lines,
                      f'Please say which one, for example: need(code="{first.code}", country="{country_name(first.country)}")'])


def _elsewhere(name: str, country: str | None, region: str) -> str:
    """Where this name exists, if not in the region that was asked for."""
    t = table()
    exact, loose = _match(name, country, None)
    found = [i for i in exact or loose if t.level[i] == TOWN]
    around = list(dict.fromkeys(f"the {t.kind[up]} of {t.name[up]}" for up in t.parent[found]))
    if not found and (exact or loose):  # only a region has this name
        around = [the(t.country[(exact or loose)[0]])]
    elif len(around) == 1 and country is None:
        around[0] += f", {the(t.country[found[0]])}"
    if len(around) == 1:
        return f' It has one in {around[0]}. Please leave out "{_short(region)}".'
    return f' It has some in {_or(around[:6])}. Please use one of these instead of "{_short(region)}".' if around else ""


def _unknown(name: str, country: str | None, region: str | None, loose: list[int]) -> str:
    t = table()
    where = ", ".join(x for x in (region, country and the(country)) if x)
    text = f'waterneed has no place with the name "{_short(name)}"' + (f" in {where}." if where else ".")
    if region is not None and (elsewhere := _elsewhere(name, country, region)):
        return text + elsewhere
    if country is None:
        here = [the(c) for c in dict.fromkeys(t.country[loose])]
        return text + (f" There are places with a similar name in {_or(here[:6])}." if here else "") + ' Please add the country, such as country="Poland".'
    known = t[(t.country == country) & (t.level > COUNTRY)]
    near = _similar(name, country)
    if near:
        text += f" Did you mean {_or(list(dict.fromkeys(t.name[near]))[:4])}?"
    this = the(country)
    if known.empty:
        has = t.used[pick(country=country)] > 0
        text += f" For {this} it has " + ("one number for the whole country, and no list of towns." if has else "no list of towns and no official number.")
    elif country == "US":
        text += f" For {this} it knows counties and states, not cities."
    elif country == "ES":
        text += f" For {this} it knows the regions, and the towns of Catalonia."
    elif not (known.level == TOWN).any():
        text += f" For {this} it knows regions, not towns: {', '.join(known.name)}."
    return text + " For any other area, give a box=(west, south, east, north) or a shape."


def find(name: str, country: str | None = None, region: str | None = None) -> pd.DataFrame:
    """All places with this name or with a longer one, such as "Riva del Garda" for "Garda", and similar names if there are none."""
    if not isinstance(name, str) or not _key(name):
        raise PlaceError(f"The name of a place has to be a text, not {name!r}.")
    where = which_country(country) if country is not None else None
    exact, loose = _match(name, where, region)
    more = [i for i in _similar(name, where) if region is None or _inside(i, region)]
    return show(dict.fromkeys([*exact, *loose, *more]))


def show(ids: Iterable[int]) -> pd.DataFrame:
    """The rows of some places, for people to read."""
    t = table()
    rows = t.loc[list(ids)]
    around = np.r_[["", ""], t.name][rows.parent.to_numpy() + 1]
    return pd.DataFrame({
        "code": rows.code.to_numpy(), "name": rows.name.to_numpy(), "kind": rows.kind.to_numpy(), "region": np.where(rows.level == TOWN, around, ""),
        "country": [country_name(c) for c in rows.country], "people": rows.people.to_numpy(), "litres": rows.litres.to_numpy(), "year": rows.year.to_numpy(),
    })


@lru_cache(maxsize=1)
def _children() -> dict[int, np.ndarray]:
    t = table()
    return {int(k): v.to_numpy() for k, v in t.index.to_series().groupby(t.parent.to_numpy()) if k}


def family(place: int) -> np.ndarray:
    """The ids of a place and of all places in it."""
    out, children = [np.array([place])], _children()
    for group in out:  # grows while it runs
        out.extend(children[i] for i in group.tolist() if i in children)
    return np.concatenate(out)


@lru_cache(maxsize=1)
def _towns() -> Counter:
    """How many towns in a country have the same name."""
    t = table()
    t = t[t.level == TOWN]
    return Counter(zip(t.country, t.name))


def label(place: int) -> str:
    """The name of a place with as much around it as needed, such as "Maricopa County, Arizona, United States"."""
    row = table().loc[place]
    if row.level == COUNTRY:
        return row["name"]
    text, same = row["name"], _towns()[row.country, row["name"]]
    if row.level == REGION and same:
        text += f" ({row.kind})"
    elif row.level == TOWN and (row.country == "US" or same > 1):
        text += f", {table().name[row.parent]}"
    return f"{text}, {country_name(row.country)}"
