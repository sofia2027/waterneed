"""Does a freshly installed waterneed work? Run it in an empty environment, without the tests."""

from importlib.metadata import version

import waterneed as wn

assert wn.__version__ == version("waterneed"), "update __version__ in __init__.py"

need = wn.need("Zakopane", country="Poland")
print(need)
assert need.people > 20_000 and 3_000 < need.m3_per_day < 4_500 and need.low < need.m3_per_day < need.high
assert need.towns.litres_from.tolist() == ["own"]
assert wn.need(country="Nigeria").m3_per_day is None  # no official number, no guess

assert (wn.per_person().litres_from == "own").sum() > 50_000
assert len(wn.sources()) > 40
wn.citation(need)

area = wn.need(box=(10.50, 45.42, 10.90, 45.92))  # Lake Garda, loads a few pieces of the population map
print(area)
assert 250_000 < area.people < 350_000 and len(area.towns) > 50
