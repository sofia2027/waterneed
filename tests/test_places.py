from types import SimpleNamespace

import numpy as np
import pytest

from waterneed import places


def pick(*args, **more):
    row = places.table().loc[places.pick(*args, **more)]
    return SimpleNamespace(**row.to_dict())  # because row.name is the index in pandas


def test_the_table_is_complete():
    t = places.table()
    assert t.index[0] == 1 and t.index.is_monotonic_increasing
    assert not t.name.isna().any() and not t.duplicated(["country", "code"]).any()
    assert set(t.level) == {0, 1, 2}
    assert (t.loc[t.parent[t.level == 2]].level == 1).all()  # each town is in a region of the same country
    assert (t.loc[t.parent[t.level == 2]].country.values == t.country[t.level == 2].values).all()
    assert len(t[t.level == 2]) > 50_000 and (t.level == 0).sum() > 200
    assert (t.litres.dropna() > 0).all()


@pytest.mark.parametrize("text", ["Poland", "poland", " PL", "pol", "Polska", "Polen"])
def test_countries_have_many_names(text):
    assert places.which_country(text) == "PL"


@pytest.mark.parametrize("text, code", [("USA", "US"), ("United States of America", "US"), ("UK", "GB"), ("Holland", "NL"), ("Türkiye", "TR"),
                                        ("Turkey", "TR"), ("Côte d'Ivoire", "CI"), ("Namibia", "NA"), ("NA", "NA"), ("Kosovo", "XK")])
def test_more_countries(text, code):
    assert places.which_country(text) == code


@pytest.mark.parametrize("text, words", [("Polnad", "Poland"), ("England", "United Kingdom"), ("Puerto Rico", "United States"), ("Atlantis", "country"), ("", "country"), (5, "country")])
def test_a_wrong_country_gets_a_hint(text, words):
    with pytest.raises(places.PlaceError, match=words):
        places.which_country(text)


@pytest.mark.parametrize("name, country, found", [
    ("Zakopane", "Poland", "Zakopane"), ("ZAKOPANE", "PL", "Zakopane"), ("Lodz", "Poland", "Łódź"), ("Warsaw", "Poland", "Warszawa"),
    ("Rome", "Italy", "Roma"), ("Munich", "Germany", "München"), ("Köln", "Germany", "Köln"), ("Lisbon", "Portugal", "Lisboa"),
    ("Bozen", "Italy", "Bolzano/Bozen"), ("Maricopa", "USA", "Maricopa County"), ("Maricopa County", "USA", "Maricopa County"),
    ("L'Hospitalet de Llobregat", "Spain", "L'Hospitalet de Llobregat"), ("Hospitalet de Llobregat", "Spain", "L'Hospitalet de Llobregat"),
    ("None", "Italy", "None"), ("Madrid", "Spain", "Comunidad de Madrid"), ("Stockholm", "Sweden", "Stockholm county"), ("Kuala Lumpur", "Malaysia", "Selangor, Kuala Lumpur and Putrajaya"),
    ("Sao Paulo", "Brazil", "São Paulo"), ("Paris", "France", "Paris"), ("Marseille", "France", "Marseille"), ("Ontario", "Canada", "Ontario"),
])
def test_finds_places_by_name(name, country, found):
    assert pick(name, country).name == found


def test_a_town_comes_before_its_region():
    assert pick("São Paulo", "Brazil").kind == "municipality"
    assert pick("Torino", "Italy").kind == "municipality"
    assert pick("Washington", "USA").kind == "state"  # the state has just this name, 31 counties only a similar one


def test_a_part_of_a_country_without_the_country():
    assert pick("Puerto Rico").country == "US"
    with pytest.raises(places.PlaceError, match="United Kingdom"):
        places.pick("England")


def test_the_country_can_be_left_out():
    assert pick("Zakopane").country == "PL"
    assert pick("Norway").level == 0
    assert pick(None, "Norway").level == 0


def test_names_that_exist_twice_are_never_picked():
    with pytest.raises(places.PlaceError) as error:
        places.pick("Bolesławiec", "Poland")
    text = str(error.value)
    assert 'code="0201011"' in text and 'code="0201022"' in text and "rural municipality" in text and "people" in text
    with pytest.raises(places.PlaceError, match="and [0-9]+ more"):
        places.pick("Washington County", "USA")


def test_choosing_among_equal_names():
    assert pick("Washington County", "USA", region="Oregon").code == "41067"
    assert pick(code="0201022", country="Poland").kind == "rural municipality"
    assert pick(code="0201022").country == "PL"
    with pytest.raises(places.PlaceError, match="code"):
        places.pick(code="999", country="Poland")
    with pytest.raises(places.PlaceError, match="Oregon"):
        places.pick("Zakopane", "USA", region="Oregon")


@pytest.mark.parametrize("name, country, words", [
    ("Zakopan", "Poland", "Zakopane"),               # a typing error
    ("Sydney", "Australia", "whole country"),         # only one number for the country
    ("Phoenix", "USA", "counties"),                   # counties, not cities
    ("Sevilla", "Spain", "regions"),
    ("Xyzzy", None, "country"),
    ("", "Poland", "name"),
])
def test_an_unknown_name_gets_a_hint(name, country, words):
    with pytest.raises(places.PlaceError, match=words):
        places.pick(name, country)


def test_an_unknown_town_in_a_country_without_a_number():
    with pytest.raises(places.PlaceError) as problem:
        places.pick("Nairobi", "Kenya")
    assert "no list of towns and no official number" in str(problem.value) and "one number" not in str(problem.value)
    with pytest.raises(places.PlaceError, match="one number for the whole country"):
        places.pick("Vienna", "Austria")


def test_a_place_with_all_places_in_it():
    t = places.table()
    poland = places.family(places.pick(None, "Poland"))
    assert set(poland) == set(t.index[t.country == "PL"])
    catalonia = places.family(places.pick("Catalonia", "Spain"))
    assert t.loc[catalonia].level.value_counts()[2] == 947
    assert places.family(places.pick("Zakopane", "Poland")).tolist() == [places.pick("Zakopane", "Poland")]


def test_litres_come_from_the_town_then_the_region_then_the_country():
    t = places.table()
    own = t.litres.between(20, 1000)
    np.testing.assert_array_equal(t.used[own], t.litres[own])
    assert (t.step[own] == "own").all()
    other = t[~own & t.used.notna()]
    assert set(other.step) == {"region"} and (other.basis == other.parent).all()
    assert (t.used.dropna().between(20, 1000)).all()  # doubtful numbers are never used
    no_number = t[t.used.isna()]
    assert (no_number.level == 0).all() and "IN" in set(no_number.country)
    assert (t.step[t.used.isna()] == "none").all()


def test_the_label_says_enough():
    assert places.label(places.pick("Zakopane", "Poland")) == "Zakopane, Poland"
    assert places.label(places.pick("Maricopa", "USA")) == "Maricopa County, Arizona, United States"
    assert places.label(places.pick(None, "Norway")) == "Norway"
    assert "Powiat" in places.label(places.pick(code="0201011", country="Poland"))  # there are three with this name


def test_the_label_of_a_region_is_not_the_one_of_its_town():
    assert places.label(places.pick("Roma", "Italy")) == "Roma, Italy"
    assert places.label(places.pick(code="058", country="Italy")) == "Roma (province), Italy"


@pytest.mark.parametrize("text, name, country", [
    ("Zakopane, Poland", "Zakopane", "Poland"), ("Zakopane,Polska", "Zakopane", "Poland"), ("Los Angeles, California", "Los Angeles", "USA"),
    ("Maricopa County, Arizona, United States", "Maricopa", "USA"), ("Castell d'Aro, Platja d'Aro i s'Agaró", "Castell d'Aro, Platja d'Aro i s'Agaró", "Spain"),
])
def test_what_stands_after_a_comma(text, name, country):
    assert places.pick(text) == places.pick(name, country)


def test_the_name_in_an_answer_leads_back_to_the_town():
    t = places.table()
    towns = t.index[t.level == places.TOWN][::499]
    assert len(towns) > 100
    for place in towns:
        try:
            assert places.pick(places.label(place)) == place
        except places.PlaceError as problem:  # two in the same region
            assert f'code="{t.code[place]}"' in str(problem)


@pytest.mark.parametrize("name, words", [("my area.geojson", "read_file"), ("C:/data/basin.SHP", "read_file"), ("area.gpkg", "read_file"), ('{"type": "Polygon"}', "json.loads")])
def test_a_file_is_not_a_place(name, words):
    with pytest.raises(places.PlaceError, match=words):
        places.pick(name)


def test_a_very_long_text_is_not_repeated():
    with pytest.raises(places.PlaceError) as problem:
        places.pick("x" * 5000, "Poland")
    assert len(str(problem.value)) < 400


def test_find_looks_for_words_in_names():
    found = places.find("Garda", "Italy").name.tolist()
    assert found[0] == "Garda" and {"Desenzano del Garda", "Riva del Garda"} <= set(found) and "Gardone Riviera" not in found
    assert len(places.find("Neustadt", "Germany")) > 1
    assert "Riva del Garda" in places.find("riva GARDA").name.tolist()


def test_an_unknown_name_gets_the_longer_names_with_this_word():
    with pytest.raises(places.PlaceError, match="Desenzano del Garda"):
        places.pick("Desenzano", "Italy")


@pytest.mark.parametrize("text, words", [
    ("Rome, Lazio, Italy", 'It has one in the province of Roma. Please leave out "Lazio"'),
    ("Venice, Veneto", 'It has one in the province of Venezia, Italy. Please leave out "Veneto"'),
    ("Orange County, Nevada, USA", "It has some in the state of California, the state of Florida"),
    ("Houston, TX", "It has some in the state of Alabama, the state of Georgia"),
    ("Oslo, Viken, Norway", 'It has one in the county of Oslo - Oslove. Please leave out "Viken"'),
    ("Ontario, Quebec, Canada", 'It has one in Canada. Please leave out "Quebec"'),
])
def test_a_region_that_does_not_fit(text, words):
    with pytest.raises(places.PlaceError, match=words):
        places.pick(text)
