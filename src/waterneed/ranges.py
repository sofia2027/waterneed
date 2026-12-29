"""How far off can an answer be? Nine in ten places are inside the range.

Four things can be wrong. How much each of them matters was measured with official numbers, by
tools/make_ranges.py. All four matter less when more people live in the area.

* age: the litres are of another year. Towns change their number from year to year.
* area: the number of a region or a country stands for a town, or the number of a town for a part of it.
* map: the people come from the population map alone, without an official count.
* moved: the official count was moved from another year.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

FILE = Path(__file__).parent / "data" / "ranges.csv"
WHOLE = 0.995  # a town with this share of its people in the area is a whole one


@lru_cache(maxsize=1)
def _table() -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, float]]:
    """For each reason: sizes of places, how far down and up it can be (as logarithms), and how it grows with the years."""
    t = pd.read_csv(FILE)
    return {reason: (np.log(r.people.to_numpy()), r.low.to_numpy(), r.high.to_numpy(), float(r.power.iloc[0])) for reason, r in t.groupby("reason")}


def width(reason: str, people: float, years: float = 1) -> np.ndarray:
    """How far down and up a number can be, as logarithms, for a place with so many people."""
    size, low, high, power = _table()[reason]
    at = np.log(max(people, 1))
    return np.array([np.interp(at, size, low), np.interp(at, size, high)]) * (years ** power if years else 0)


def around(parts: pd.DataFrame) -> tuple[float, float]:
    """The factors for the lower and the upper end of a sum.

    One row per town, with: ``country``; ``people`` in the area; ``weight`` (its part of the sum); ``basis``, the place
    whose litres are used (0: the litres are given), and if they are its ``own``; ``basis_people``, everybody in that place;
    ``litres_years`` and ``count_years``, how old the numbers are; ``counted``, if there's an official count; ``inside``,
    the share of the town's people who live in the area.
    """
    total = parts.weight.sum()
    if not total > 0:
        return 1.0, 1.0
    d = parts.assign(weight=parts.weight / total)
    square = np.zeros(2)

    def add(rows: pd.DataFrame, reason: str, people: float, years: float = 1, share: float = 1) -> None:
        square[:] += (rows.weight.sum() * share * width(reason, people, years)) ** 2

    has = d[d.basis > 0]
    for _, rows in has.groupby(["country", "litres_years"]):  # the numbers of one country go up and down together
        wider = rows[~rows.own].drop_duplicates("basis")
        add(rows, "age", rows.people[rows.own].sum() + wider.basis_people.sum(), max(rows.litres_years.iloc[0], 1))
    for _, rows in has[~has.own].groupby("basis"):
        everybody, here = rows.basis_people.iloc[0], rows.people.sum()
        add(rows, "area", here, share=max(1 - here / everybody, 0) if everybody > 0 else 1)
    for _, rows in d[~d.counted].groupby("country"):
        add(rows, "map", rows.people.sum())
    for _, rows in d[d.counted & (d.count_years > 0)].groupby(["country", "count_years"]):
        add(rows, "moved", rows.people.sum(), rows.count_years.iloc[0])
    for _, rows in d[d.counted & (d.inside < WHOLE)].groupby(level=0):  # a part of a town: how many people, and do they use as much as the others?
        rest = 1 - rows.inside.iloc[0]
        add(rows, "map", rows.people.iloc[0], share=rest)
        if (rows.basis > 0).all() and rows.own.all():
            add(rows, "area", rows.people.iloc[0], share=rest)
    low, high = np.exp(np.sqrt(square) * [-1, 1])
    return float(low), float(high)
