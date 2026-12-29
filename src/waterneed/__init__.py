"""How much tap water do the people of a town, a river basin or a country need?"""

from . import origins as _origins
from .answer import Need
from .asking import find, need, people, per_person, sources
from .places import PlaceError
from .population import MapError

__version__ = "0.1.0"
__all__ = ["MapError", "Need", "PlaceError", "citation", "find", "need", "people", "per_person", "sources"]


def citation(need: Need | None = None) -> None:
    """Print what to cite when you publish something made with waterneed.

    With an answer of ``need``, the offices behind its numbers are named as well.
    """
    if need is not None and not isinstance(need, Need):
        raise TypeError(f"citation takes an answer of need, not {need!r}.")
    print(f"Cite the population map as:\n{_origins.MAP}\n\n"
          f"Cite waterneed as:\nLazar, S. (2026). waterneed {__version__}. https://github.com/sofia2027/waterneed")
    if need is not None:
        used = _origins.used_by(need._rows)
        if len(used):
            print("\nThe numbers of this answer come from:")
            for r in used.itertuples():
                print(f"{r.organisation}: {r.title}, {r.year}. {r.url} ({r.licence})" if r.year else f"{r.organisation}: {r.title}. {r.url} ({r.licence})")
