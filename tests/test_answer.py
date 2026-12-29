import io
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from helpers import edges, settle, squares_of
from shapely.geometry import box
from store import finer

import waterneed as wn
from waterneed import answer, counting, places, projection, squares


def row(name, country, **more):
    place = places.pick(name, country, **more)
    return SimpleNamespace(**places.table().loc[place].to_dict(), id=place)


def test_a_town_with_its_own_number():
    zakopane = row("Zakopane", "Poland")
    need = wn.need("Zakopane", country="Poland")
    assert (need.label, need.year, need.people, need.litres) == ("Zakopane, Poland", 2025, zakopane.people, zakopane.litres)
    assert need.m3_per_day == pytest.approx(zakopane.people * zakopane.litres / 1000)
    assert need.m3_per_second == pytest.approx(need.m3_per_day / 86_400)
    assert need.low < need.m3_per_day < need.high
    text = str(need)
    assert text.splitlines()[0] == "Zakopane, Poland"
    for words in (f"{zakopane.people:,.0f} people in 2025: the official count\n", f"{zakopane.litres} litres per person per day: its own number of 2025, homes only",
                  "m³ a day, likely between", "With the average of Poland"):
        assert words in text
    assert repr(need) == text


def test_another_year_moves_the_count_and_widens_the_range():
    now, later = (wn.need("Zakopane", country="Poland", year=year) for year in (2025, 2030))
    assert "the official count of 2025, moved to 2030 with the population map" in str(later)
    assert later.high / later.m3_per_day > now.high / now.m3_per_day
    assert later.people == round(counting.people(2030)[row("Zakopane", "Poland").id])


def test_a_town_without_a_number_takes_the_one_of_its_region():
    town = row("Szczawa", "Poland")
    region = places.table().loc[town.parent]
    need = wn.need("Szczawa", country="Poland")
    assert need.litres == region.litres and need.towns.litres_from[0] == "region"
    assert f"the average of {region['name']}, of 2025, homes only" in str(need) and "Szczawa has no number of its own" in str(need)
    own = wn.need("Zakopane", country="Poland")
    assert need.high / need.m3_per_day > own.high / own.m3_per_day


def test_a_doubtful_number_is_named_and_not_used():
    text = str(wn.need("Davis County", country="USA", region="Utah"))
    assert "the average of Utah" in text and "Its own number, 1,097.8 litres, is doubtful" in text


def test_your_own_litres():
    need = wn.need("Zakopane", country="Poland", litres=120)
    assert need.litres == 120 and need.towns.litres_from[0] == "yours" and pd.isna(need.towns.source[0])
    assert need.low == need.high == need.m3_per_day  # the count is official and of the same year
    assert "120 litres per person per day: your own number" in str(need) and "likely" not in str(need)
    assert "With its official number, 148.5 litres" in str(need)
    assert "This range is about the people, not about your litres" in str(wn.need("Zakopane", country="Poland", litres=120, year=2030))


def test_a_country_without_a_number_gives_only_people():
    need = wn.need(country="Nigeria")
    assert (need.litres, need.m3_per_day, need.m3_per_second, need.low, need.high) == (None,) * 5
    assert need.people > 200e6
    text = str(need)
    assert "no official number of litres" in text and "World Health Organization" in text and 'need(country="Nigeria", litres=80)' in text
    assert f"{need.people * 0.05:,.0f} m³ a day" in text and f"{need.people * 0.1:,.0f} m³ a day" in text
    assert wn.need(country="Nigeria", litres=80).m3_per_day == pytest.approx(need.people * 0.08)


def test_a_whole_country_with_towns():
    need = wn.need(country="Poland")
    towns = need.towns
    assert len(towns) == 2479 and need.people == towns.people.sum()
    assert need.m3_per_day == pytest.approx(towns.m3_per_day.sum()) and need.litres == round(need.m3_per_day * 1000 / need.people, 1)
    assert "2,479 towns" in str(need) and "litres per person per day on average" in str(need)
    assert need.high / need.m3_per_day < 1.15  # much is averaged out


def test_a_whole_country_with_one_number():
    text = str(wn.need(country="Austria"))
    assert "from the population map" in text and "one number for the whole country, of 2024, homes only" in text
    assert "one number for the whole region, of 2024, homes only" in str(wn.need("Andalucía", country="Spain"))
    assert "The litres are the ones of England" in str(wn.need(country="UK"))


def test_a_country_with_numbers_for_its_regions():
    spain = wn.need(country="Spain")
    text = str(spain)
    assert "homes only, of 2024 to 2025" in text and "For each place it's the number of its region." in text
    assert "places" in text.splitlines()[1] and "don't count the same" not in text
    assert spain.high / spain.m3_per_day > 1.05
    barcelona = str(wn.need("Barcelona", country="Spain"))
    assert "the average of Barcelonès, of 2025, homes only. Barcelona has no number of its own." in barcelona


def test_towns_and_people_outside_of_towns():
    france = wn.need(country="France")
    second = str(france).splitlines()[1]
    assert f"in {(france.towns.region.notna()).sum():,} towns" in second
    assert "outside its towns" in " ".join(france.towns.name)


def test_the_region_is_called_by_its_kind():
    assert "the number of its province" in str(wn.need(country="Canada"))
    assert "the number of their state" in str(wn.need(country="USA"))


def test_one_town_without_a_number(store):
    text = str(wn.need(settle(store, ("Zakopane", "Poland"), ("Tokarnia", "Poland"))))
    assert "1 of 2 towns has its own number (" in text and "For the other one it's the number of its county." in text


def test_several_towns_without_a_number(store):
    text = str(wn.need(settle(store, ("Zakopane", "Poland"), ("Rabka-Zdrój", "Poland"), ("Tokarnia", "Poland"), ("Szczawa", "Poland"))))
    assert "2 of 4 towns have their own number (" in text and "For the others it's the number of their county." in text


def test_a_corner_of_a_country_without_towns_is_one_of_the_places(store):
    """Most people live in one town in Germany, and a few in a village in Czechia, which has only one number."""
    town, czechia = places.pick("Hof", "Germany"), places.pick(country="Czechia")
    cells = squares_of(town)
    west, south, east, north = edges(cells)
    corner = next(c for c in squares_of(czechia) if edges([c])[2] < east + 0.3 and south < edges([c])[1] < north)
    people = dict.fromkeys(cells, counting.on_map(2025)[town] / len(cells)) | {corner: 60.0}
    store.put(2025, finer(people), 100)
    need = wn.need(box(west, south, max(east, edges([corner])[2]), north))
    assert need.towns.litres_from.tolist() == ["own", "country"]
    text = str(need)
    assert "people in 2025, in 2 places: " in text
    assert "1 of 2 places has its own number (99% of the people). For the other one it's the number of its country." in text


@pytest.mark.parametrize(("names", "words"), [
    (["Hof", "Landkreis Hof"], "All 2 districts have their own number (99% of the people)."), (["Zakopane"], "The town has its own number (99% of the people).")])
def test_people_outside_the_towns_are_not_a_place(store, names, words):
    """A few people live in squares of the country that belong to none of its towns."""
    country = "Germany" if len(names) > 1 else "Poland"
    d = wn.need(settle(store, *((name, country) for name in names)))._rows
    rest = d.iloc[[0]].assign(id=places.pick(country=country), level=places.COUNTRY, kind="country", here=5, litres_from="country", m3=0.6, counted=False)
    text = str(answer.Need("Your area", 2025, pd.concat([d, rest])))
    assert ("in 2 districts: " if len(names) > 1 else " people in 2025: ") in text
    assert f"{words} For everybody else it's the number of their country." in text


def test_an_area_with_two_ways_of_counting(store):
    shape = settle(store, ("Zakopane", "Poland"), ("Albufeira", "Portugal"))
    need = wn.need(shape)
    assert need.label == "Your area" and len(need.towns) == 2
    assert need.people == wn.need("Zakopane", country="Poland").people + wn.need("Albufeira", country="Portugal").people
    assert need.towns.name.tolist() == ["Albufeira", "Zakopane"]  # the largest first
    text = str(need)
    assert "in 2 towns" in text and "homes only (Poland)" in text and "all tap water (Portugal)" in text and "Compare" in text


def test_people_without_a_number_are_not_in_the_sum(store):
    shape = settle(store, ("Zakopane", "Poland"), (None, "Jamaica"))
    need = wn.need(shape)
    zakopane = wn.need("Zakopane", country="Poland")
    assert need.m3_per_day == pytest.approx(zakopane.m3_per_day) and need.people > 2e6
    assert need.litres == zakopane.litres
    assert "Jamaica" in str(need) and "aren't in the m³" in str(need)


def test_nobody_lives_at_sea(store):
    store.put(2025, {(10, 10): 5.0})
    need = wn.need(box=(-150, -1, -140, 1))
    assert need.people == 0 and need.m3_per_day is None and need.towns.empty
    assert "Nobody lives" in str(need)


def test_a_few_people_beyond_the_coast_are_not_a_place(store):
    x, y = projection.to_map(np.array([176.8]), np.array([-18.0]))  # in the sea, where the coast line and the map don't agree
    col, row = int((x[0] - projection.WEST) // 1000), int((projection.NORTH - y[0]) // 1000)
    assert squares.window(col, row, 1, 1)[0, 0] == 0
    store.put(2025, dict.fromkeys(squares_of(places.pick(country="Fiji")), 50.0) | {(col, row): 50.0})
    text = str(wn.need(box=(176.5, -19.5, 179.9, -15.5)))
    assert "for Fiji, so it gives no m³" in text and "places" not in text.splitlines()[1]


def test_lists_of_countries(store):
    store.put(2025, dict.fromkeys(squares_of(places.pick(country="Jamaica")), 9.0) | dict.fromkeys(squares_of(places.pick(country="Haiti")), 1.0))
    assert "for Jamaica and Haiti, so it gives no m³" in str(wn.need(box=(-79, 17, -71, 21)))


def test_a_part_of_a_country_with_one_number(store):
    london = {c: 100.0 for c in squares_of(places.pick(country="United Kingdom"))}
    store.put(2025, london)
    text = str(wn.need(box=(-3.0, 51.0, 0.3, 53.0)))
    assert "Note: The United Kingdom lies only partly in the area." in text and "ones of England" in text


def test_a_part_of_a_town_is_less_sure(store):
    shape = settle(store, ("Zakopane", "Poland"))
    west, south, east, north = shape.bounds
    part = wn.need(box(west, south, east, (south + north) / 2))
    whole = wn.need("Zakopane", country="Poland")
    assert 0 < part.people < whole.people
    assert part.high / part.m3_per_day > whole.high / whole.m3_per_day
    assert "partly" in str(part) and "a part of the official count, by the population map" in str(part)


def test_everything_can_be_checked_by_hand(tmp_path):
    need = wn.need("Catalonia", country="Spain")
    towns = need.towns
    assert (towns.people == towns.people.astype(int)).all()
    known = towns[towns.litres.notna()]
    pd.testing.assert_series_equal(known.m3_per_day, (known.people * known.litres / 1000).round(4), check_names=False)
    need.to_csv(tmp_path / "need.csv")
    again = pd.read_csv(io.BytesIO((tmp_path / "need.csv").read_bytes()), encoding="utf-8-sig", dtype={"code": str})
    assert again.people.sum() == need.people and again.columns.tolist() == towns.columns.tolist() and "L'Hospitalet de Llobregat" in set(again.name)


def test_old_litres_are_mentioned():
    assert "10 years" in str(wn.need("Maricopa", country="USA"))
    assert "years" not in str(wn.need("Zakopane", country="Poland"))


def test_a_flow_that_can_be_laid_next_to_a_river():
    assert "m³/s" in str(wn.need(country="Poland")) and "m³/s" not in str(wn.need("Szczawa", country="Poland"))
