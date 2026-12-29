"""Where the numbers come from, and what to cite."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

FILE = Path(__file__).parent / "data" / "sources.csv"
MAP = ("Schiavina, M., Freire, S., MacManus, K. (2023). GHS-POP R2023A - GHS population grid multitemporal (1975-2030). "
       "European Commission, Joint Research Centre (JRC). https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE")


@lru_cache(maxsize=1)
def table() -> pd.DataFrame:
    """All sources: what they give (litres, people, borders or the map), who publishes them, the year, the address and the terms of use."""
    return pd.read_csv(FILE, dtype=str, keep_default_na=False)


def used_by(rows: pd.DataFrame) -> pd.DataFrame:
    """The sources behind the rows of one answer."""
    t = table()
    where = {"ct" if code[:2].isdigit() and country == "ES" else country.lower() for country, code in zip(rows.country.fillna(""), rows.code.fillna(""))}
    keys = set(rows.litres_source.dropna()) | {f"{c}_people" for c in where} | {f"{c}_borders" for c in where}
    return t[t.key.isin(keys)]
