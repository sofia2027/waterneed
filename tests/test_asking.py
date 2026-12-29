import re
from pathlib import Path

import geopandas as gpd
import pytest
from helpers import settle
from shapely.geometry import box, mapping

import waterneed as wn
from waterneed import places


def test_the_country_alone_is_enough():
    assert wn.need("Austria").label == wn.need(country="Austria").label == "Austria"


@pytest.mark.parametrize("arguments, words", [
    ({}, "Which place"),
    ({"place": "Zakopane", "box": (19, 49, 20, 50)}, "one way"),
    ({"place": "Zakopane", "code": "1217011"}, "one way"),
    ({"box": (19, 49, 20, 50), "country": "Poland"}, "country"),
    ({"box": (20, 49, 19)}, "four numbers"),
    ({"place": 5}, "shape"),
    ({"place": "Zakopane", "country": "Poland", "litres": "120"}, "litres"),
    ({"place": "Zakopane", "country": "Poland", "litres": -5}, "litres"),
    ({"place": "Zakopane", "country": "Poland", "litres": 0}, "litres"),
    ({"place": "Zakopane", "country": "Poland", "litres": 0.12}, "m³"),
    ({"place": "Zakopane", "country": "Poland", "litres": float("nan")}, "litres"),
    ({"place": "Zakopane", "country": "Poland", "year": 2031}, "2030"),
    ({"place": "Zakopane", "country": "Poland", "year": "2025"}, "year"),
])
def test_a_wrong_question_gets_a_clear_answer(arguments, words):
    with pytest.raises((ValueError, TypeError), match=words):
        wn.need(**arguments)


def test_shapes_of_all_kinds(store):
    shape = settle(store, ("Zakopane", "Poland"))
    people = wn.need("Zakopane", country="Poland").people
    in_metres = gpd.GeoDataFrame(geometry=[shape], crs=4326).to_crs(2180)
    for given in (shape, mapping(shape), in_metres):
        assert wn.need(given).people == people
    assert wn.need(box=shape.bounds).people == people
    assert wn.people(shape) == people


def test_a_region_with_the_name_of_a_town_is_mentioned():
    need = wn.need("Torino", country="Italy")
    assert need.towns.kind[0] == "municipality" and len(need.towns) == 1
    assert 'need(code="001", country="Italy")' in str(need) and "province" in str(need)
    assert len(wn.need(code="001", country="Italy").towns) > 300
    assert "There's also" not in str(wn.need("Zakopane", country="Poland"))
    for city, country in (("Paris", "France"), ("Oslo", "Norway")):  # the only town of its region: the same place twice
        assert "There's also" not in str(wn.need(city, country=country))


def test_only_the_people():
    zakopane = places.table().loc[places.pick("Zakopane", "Poland")]
    people = wn.people("Zakopane", country="Poland")
    assert people == zakopane.people and isinstance(people, int)
    assert wn.people(country="Nigeria", year=1990) < wn.people(country="Nigeria")


def test_the_litres_of_every_town():
    poland = wn.per_person("Poland")
    assert len(poland) == 2479 and {"name", "kind", "region", "litres", "used", "litres_from", "year", "counts", "people"} <= set(poland)
    assert poland.used.between(20, 1000).all()
    assert (poland.litres[poland.litres_from == "own"] == poland.used[poland.litres_from == "own"]).all()
    assert wn.per_person("Austria").name.tolist() == ["Austria"]
    assert set(wn.per_person("Spain").kind) >= {"region", "municipality"}
    everything = wn.per_person()
    assert len(everything) > 56_000 and everything.country.nunique() > 200
    assert wn.per_person("Nigeria").used.isna().all()
    for country in ("Austria", "Nigeria", "Spain"):  # both tables say the same
        asked = wn.need(country=country).towns.set_index("code").litres_from
        listed = wn.per_person(country).set_index("code").litres_from
        assert (asked == listed.reindex(asked.index)).all()


def test_find():
    assert "Zakopane" in set(wn.find("zakopan", "Poland").name)
    assert len(wn.find("Washington County", "USA")) > 20


def test_every_number_has_a_source():
    sources = wn.sources()
    assert {"organisation", "title", "year", "url", "licence"} <= set(sources)
    keys = set(sources.key)
    assert set(places.table().source.dropna()) <= keys
    counted = places.table()
    counted = {"ct" if c == "ES-CT" else c.lower() for c in counted.country[counted.people.notna()]}
    assert {f"{c}_people" for c in counted} <= keys
    assert sources.url.str.startswith("http").all() and not sources.duplicated("key").any()


def test_what_to_cite(capsys):
    wn.citation()
    text = capsys.readouterr().out
    assert "Lazar, S. (2026). waterneed" in text and "10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE" in text and "Statistics Poland" not in text
    wn.citation(wn.need("Zakopane", country="Poland"))
    text = capsys.readouterr().out
    assert text.count("Statistics Poland") >= 2 and "GUGiK" in text and "Istat" not in text


def test_the_version_is_the_one_of_the_package():
    project = (Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "(.+)"$', project, re.MULTILINE)[1] == wn.__version__


def test_a_box_over_a_country_without_towns(store):
    store.put(2025, {(x, y): 10.0 for x in range(18_400, 18_600) for y in range(8_000, 8_200)})  # Gulf of Guinea and Nigeria
    need = wn.need(box=(3, 5, 9, 9))
    assert need.people > 0 and need.m3_per_day is None or need.litres is not None
    assert wn.need(box(3, 5, 9, 9)).people == need.people


def test_litres_of_a_region_with_the_name_of_its_town():
    t = wn.per_person("Italy", "Venezia")
    assert len(t) > 40 and {"Venezia", "Jesolo"} <= set(t.name) and set(t.region) == {"Venezia"}
    assert len(wn.per_person("Brazil", region="São Paulo")) > 500
    assert wn.per_person("Italy", "Jesolo").name.tolist() == ["Jesolo"]


def test_citation_wants_an_answer():
    with pytest.raises(TypeError, match="answer of need"):
        wn.citation("Zakopane")
