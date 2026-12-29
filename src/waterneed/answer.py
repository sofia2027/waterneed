"""The answer to a question: people x litres per person, in words and as a table."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import counting, origins, places, ranges

WORDS = {"homes": "homes only", "small": "homes and small businesses", "all": "all tap water"}
ONE_TAP, MORE_TAPS = 50, 100  # litres per person per day, the levels of the World Health Organization
OLD = 10  # years between the litres and the people that are worth a note
FLOW = 0.1  # m³/s; smaller flows aren't printed
_ONE = {"towns": "town", "counties": "county", "districts": "district", "places": "place"}


def rows(people: pd.Series, inside: pd.Series | float, year: int, litres: float | None) -> pd.DataFrame:
    """One row for each place that has people, with everything that the answer needs to know about it."""
    t = places.table()
    d = t.reindex(people.index).assign(id=people.index, here=people.round().astype("int64"), inside=inside, counted=counting.counted()[people.index])
    d = d[d.here > 0].sort_values("here", ascending=False, kind="stable")
    basis = np.zeros(len(d), int) if litres is not None else d.basis.fillna(0).to_numpy(int)
    of = t.reindex(basis)
    d["basis"], d["litres_of"], d["litres_year"] = basis, of.name.to_numpy(), of.year.to_numpy()
    d["counts"], d["litres_source"] = of.what.to_numpy(), of.source.to_numpy()
    d["per_person"] = d.used if litres is None else float(litres)
    d["litres_from"] = "yours" if litres is not None else whose(basis)
    d["m3"] = (d.here * d.per_person / 1000).round(4)
    d["count_age"] = (d.people_year - year).abs().where(d.counted, 0)
    return d


def whose(basis) -> np.ndarray:
    """In one word, the place whose number is used: "own" for the town itself, or its "region" or "country"."""
    level = np.r_[-1, places.table().level][np.asarray(basis, int)]
    return np.array(["country", "region", "own", "none"], object)[level]


def _around(d: pd.DataFrame, year: int, weight: pd.Series) -> tuple[float, float]:
    """The factors for the range of a sum over these rows."""
    if d.empty:
        return 1.0, 1.0
    own = d.litres_from == "own"
    everybody = {b: counting.whole(b, year).sum() for b in d.basis[~own].unique() if b}
    return ranges.around(pd.DataFrame({
        "country": d.country.fillna(""), "people": d.here, "weight": weight, "basis": d.basis, "own": own, "basis_people": d.basis.map(everybody).fillna(0),
        "litres_years": (d.litres_year - year).abs().fillna(0), "counted": d.counted, "count_years": d.count_age, "inside": d.inside}).reset_index(drop=True))


class Need:
    """How much water the people of a place need. ``print`` shows it in words, ``towns`` is the table behind it.

    people          the people who live there in ``year``
    litres          litres per person per day, the average of all people whose place has a number
    m3_per_day      people x litres / 1000, and the same as a flow in ``m3_per_second``
    low, high       nine in ten answers are between these two, in m³ a day
    towns           one row per town, with the year and the source of its number and what it counts
    notes           what else is worth knowing
    """

    def __init__(self, label: str, year: int, d: pd.DataFrame, litres: float | None = None, again: str = "", notes: tuple = ()):
        self.label, self.year, self._rows, self._yours, self._again = label, year, d, litres, again
        self.people = int(d.here.sum())
        known = d[d.per_person.notna()]
        self.litres = self.m3_per_day = self.m3_per_second = self.low = self.high = None
        if len(known):
            self.m3_per_day = float(known.m3.sum())
            self.m3_per_second = self.m3_per_day / 86_400
            self.litres = float(litres) if litres is not None else round(self.m3_per_day * 1000 / int(known.here.sum()), 1)
            low, high = _around(known, year, known.m3)
            self.low, self.high = self.m3_per_day * low, self.m3_per_day * high
        self.notes = [*notes, *self._more_notes()]

    @property
    def towns(self) -> pd.DataFrame:
        """One row per town: its people, its litres per person per day, and where both come from."""
        d = self._rows
        t = places.table()
        rest = d.id.isin(t.parent)  # people in the squares of a country that belong to none of its towns
        around = t.name.reindex(d.parent.fillna(0)).to_numpy()
        source = origins.table().set_index("key").organisation
        return pd.DataFrame({
            "code": d.code, "name": np.where(d.id == 0, "outside every country", np.where(rest, d["name"] + ", outside its towns", d["name"])), "kind": d.kind,
            "region": np.where(d.level == places.TOWN, around, None), "country": [places.country_name(c) if isinstance(c, str) else None for c in d.country],
            "people": d.here, "count_year": d.people_year.where(d.counted).astype("Int64"), "litres": d.per_person, "litres_from": d.litres_from,
            "litres_year": d.litres_year.astype("Int64"), "counts": d.counts.map(WORDS), "m3_per_day": d.m3, "source": d.litres_source.map(source),
        }).reset_index(drop=True)

    def to_csv(self, path) -> None:
        """Write the table of the towns to a file that Excel opens as well."""
        self.towns.to_csv(path, index=False, encoding="utf-8-sig")

    def __repr__(self) -> str:
        if self.people == 0:
            return f"{self.label}\nNobody lives here on the population map of {self.year}."
        lines = [self.label, self._people()]
        if self.m3_per_day is None:
            lines += self._levels()
        else:
            lines += [*self._litres(), self._water(), *self._compared()]
        return "\n".join(lines + [f"Note: {note}" for note in self.notes])

    def _people(self) -> str:
        d = self._rows
        with_count = d[d.counted]
        unit, count = _unit(d)
        where = f", in {count:,} {unit}" if count > 1 else ""
        if with_count.empty:
            how = "from the population map"
        else:
            how = "the official count" if len(d) == 1 else "official counts"
            if (with_count.people_year != self.year).any():
                how += f" of {_years(with_count.people_year)}, moved to {self.year} with the population map"
            if len(d) == 1 and d.inside.iloc[0] < ranges.WHOLE:
                how = f"a part of {how}" + ("" if "map" in how else ", by the population map")
            others = 1 - with_count.here.sum() / self.people
            if others >= 0.005:
                how += f". Where there's no count, the map alone ({others:.0%} of the people)"
        return f"{self.people:,} people in {self.year}{where}: {how}"

    def _litres(self) -> list[str]:
        d = self._rows[self._rows.per_person.notna()]
        start = f"{_plain(self.litres)} litres per person per day"
        if self._yours is not None:
            return [f"{start}: your own number"]
        of = f"of {_years(d.litres_year)}"
        if len(d) == 1:
            r = d.iloc[0]
            what = WORDS[r.counts]
            if r.basis == r.id:
                whose_ = "its own number" if r.level == places.TOWN else f"one number for the whole {'country' if r.level == places.COUNTRY else 'region'},"
                return [f"{start}: {whose_} {of}, {what}"]
            why = f"Its own number, {_plain(r.litres)} litres, is doubtful." if r.litres == r.litres else f"{r['name']} has no number of its own."
            return [f"{start}: the {'average' if r.litres_from == 'region' else 'number'} of {r.litres_of}, {of}, {what}. {why}"]
        own = d.litres_from == "own"
        unit, count = _unit(d)
        wider = _wider(d)
        everybody = f"All {count:,} {unit} have their" if count > 1 else f"The {_ONE[unit]} has its"
        if own.all():
            who = f"{everybody} own number."
        elif own.sum() == count:  # only people outside the towns are left
            who = f"{everybody} own number ({_share(d.here[own].sum() / d.here.sum())} of the people). For everybody else it's the number of their {wider}."
        elif own.any():
            has = "has its" if own.sum() == 1 else "have their"
            rest = "other one it's the number of its" if (~own).sum() == 1 else "others it's the number of their"
            who = f"{own.sum():,} of {count:,} {unit} {has} own number ({_share(d.here[own].sum() / d.here.sum())} of the people). For the {rest} {wider}."
        else:
            who = f"For each place it's the number of its {wider}."
        return [f"{start} on average, {_kinds(d)}, {of}", who]

    def _water(self) -> str:
        text = f"{self.m3_per_day:,.0f} m³ a day"
        if self.m3_per_second >= FLOW:
            text += f" = {self.m3_per_second:,.{1 if self.m3_per_second >= 10 else 2}f} m³/s"
        if self.high > self.low:
            text += ", likely between {} and {}".format(*_rounded(self.low, self.high))
        return text

    def _compared(self) -> list[str]:
        """The same people with the average of the country, or with the official number."""
        d, t = self._rows, places.table()
        if self._yours is not None:
            if len(d) == 1 and d.used.iloc[0] == d.used.iloc[0]:
                return [f"With its official number, {_plain(d.used.iloc[0])} litres, it would be {self.people * d.used.iloc[0] / 1000:,.0f} m³."]
            return []
        countries = d.country.unique()
        if len(countries) != 1 or not (d.level == places.TOWN).any() or d.per_person.isna().any():
            return []
        country = t.loc[places.pick(country=countries[0])]
        if self.label == country["name"] or set(d.counts) != {country.what} or abs(country.used / self.litres - 1) < 0.02:
            return []
        return [f"With the average of {places.the(countries[0])}, {_plain(country.used)} litres, it would be {self.people * country.used / 1000:,.0f} m³."]

    def _levels(self) -> list[str]:
        """What can be said without a number: the two levels of the World Health Organization."""
        return [f"waterneed has no official number of litres for {_names(self._rows)}, so it gives no m³.",
                "The World Health Organization names two levels:",
                f"  about {ONE_TAP} litres with one tap at home: {self.people * ONE_TAP / 1000:,.0f} m³ a day",
                f"  {MORE_TAPS} litres or more with several taps: from {self.people * MORE_TAPS / 1000:,.0f} m³ a day",
                f"With a number of your own: need({self._again}, litres=80)"]

    def _more_notes(self) -> list[str]:
        d, out = self._rows, []
        known = d[d.per_person.notna()]
        if known.empty:
            return out
        if self._yours is not None:
            return ["This range is about the people, not about your litres."] if self.high > self.low else []
        if len(known) < len(d):
            missing = d[d.per_person.isna()]
            out.append(f"{missing.here.sum():,} people live where waterneed has no official number ({_names(missing)}). They aren't in the m³. With litres=... you can give a number for everybody.")
        if known.counts.nunique() > 1:
            out.append("The numbers don't count the same. Compare the places with care.")
        years = (known.litres_year - self.year).abs()
        old = known[years >= OLD]
        if old.m3.sum() > 0.1 * self.m3_per_day:
            out.append(f"The litres are of {_years(old.litres_year)}, {_span(years[years >= OLD])} years away from {self.year}.")
        doubtful = known.litres.notna() & (known.basis != known.id)
        if doubtful.any() and len(known) > 1:
            many = doubtful.sum()
            out.append(f"{many} official {'number is' if many == 1 else 'numbers are'} doubtful (below {places.LOW} or above {places.HIGH:,} litres). The number of the {_wider(known[doubtful])} is used instead.")
        partly = known.inside < ranges.WHOLE
        if partly.any():
            out.append(f"{partly.sum():,} of the {_unit(known)[0]} {'lies' if partly.sum() == 1 else 'lie'} only partly in the area. Only the people inside are counted." if len(known) > 1
                       else f"{_start(known.iloc[0])} lies only partly in the area. Only the people inside are counted.")
        if "gb_water" in set(known.litres_source):
            out.append("The litres are the ones of England, because there is no number for the whole United Kingdom.")
        return out


def _and(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def _start(place) -> str:
    """The name of a place at the start of a sentence: Zakopane, or The United Kingdom."""
    name = places.the(place.country) if place.level == places.COUNTRY else place["name"]
    return name[0].upper() + name[1:]


def _plain(number: float) -> str:
    return f"{number:,.1f}".removesuffix(".0")


def _share(share: float) -> str:
    return f"{min(share, 0.99):.0%}" if share < 1 else "100%"


def _years(years: pd.Series) -> str:
    first, last = int(years.min()), int(years.max())
    return str(first) if first == last else f"{first} to {last}"


_span = _years


def _unit(d: pd.DataFrame) -> tuple[str, int]:
    """The word for these places, and how many there are: towns, counties, districts, or just places.

    A few people can be in squares that belong to no country, or to none of its towns. They don't change the word.
    """
    town = d.level == places.TOWN
    outside = (d.id == 0) | d.id.isin(places.table().parent)
    if not (town | outside).all() or d.here[town].sum() < 0.98 * d.here.sum():
        return "places", int((d.id > 0).sum())
    kinds = set(d.kind[town])
    return "counties" if kinds == {"county"} else "districts" if "district" in kinds and kinds <= {"district", "city"} else "towns", int(town.sum())


def _wider(d: pd.DataFrame) -> str:
    """The word for the wider places whose number is used: state, province, region or country."""
    regions = d.basis[d.litres_from == "region"].unique()
    kinds = places.table().kind[regions].unique()
    words = [kinds[0] if len(kinds) == 1 else "region"] if len(regions) else []
    return " or ".join(words + ["country"] * bool((d.litres_from == "country").any()))


def _kinds(d: pd.DataFrame) -> str:
    """What the numbers count. If they don't count the same: which country counts what."""
    names = {what: [places.the(c) for c in d.country[d.counts == what].unique()] for what in WORDS if (d.counts == what).any()}
    if len(names) == 1:
        return WORDS[next(iter(names))]
    return _and([f"{WORDS[what]} ({', '.join(who[:4])}{' and others' if len(who) > 4 else ''})" for what, who in names.items()])


def _names(d: pd.DataFrame) -> str:
    """The countries in which these places are, the ones with the most people first."""
    people = d.groupby(d.country.fillna("")).here.sum().sort_values(ascending=False)
    if len(people) > 1 and people.get("", 0) < 0.01 * people.sum():
        people = people.drop("", errors="ignore")  # a few squares beyond the coast line
    names = [places.the(c) if c else "places outside every country" for c in people.index]
    return _and(names if len(names) < 5 else [*names[:3], f"{len(names) - 3} more"])


def _rounded(low: float, high: float) -> tuple[str, str]:
    """The ends of a range without digits that mean nothing."""
    step = 10 ** max(math.floor(math.log10(max(high - low, 1) / 10)), 0)
    return tuple(f"{round(x / step) * step:,.0f}" for x in (low, high))
