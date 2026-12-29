import numpy as np
import pandas as pd
import pytest
from helpers import box_around, edges, squares_of
from shapely.geometry import Polygon, box
from store import finer

from waterneed import counting, places, projection, shapes


@pytest.fixture
def zakopane():
    return places.pick("Zakopane", "Poland")


@pytest.fixture
def small():
    """A country with a region of three towns and a region without towns, and the maps of 2020, 2025 and 2030."""
    table = pd.DataFrame({"parent": [0, 1, 1, 2, 2, 2], "level": [0, 1, 1, 2, 2, 2], "people": [np.nan, np.nan, 5000, 1000, 2000, 300],
                          "people_year": [np.nan, np.nan, 2025, 2025, 2020, 2025]}, index=range(1, 7))
    maps = np.array([[0, 0, 0], [70, 70, 70], [0, 0, 0], [4000, 4000, 4400], [900, 1000, 2000], [1000, 1000, 1000], [5, 5, 50]], float)  # row 0 = no place
    return table, maps, [2020, 2025, 2030]


def test_the_count_of_the_same_year_is_left_alone(small):
    people = counting.moved(*small, 2025)
    assert (people[3], people[4], people[6]) == (5000, 1000, 300)
    assert people[1] == 70  # squares without a town: the people on the map


def test_a_town_follows_its_region_and_a_third_of_its_own_difference(small):
    people = counting.moved(*small, 2030)
    region = (2000 + 1000 + 50) / (1000 + 1000 + 5)
    assert people[4] == pytest.approx(1000 * region ** (2 / 3) * 2 ** (1 / 3))
    since_2020 = (2000 + 1000 + 50) / (900 + 1000 + 5)
    assert people[5] == pytest.approx(2000 * since_2020 ** (2 / 3))
    assert people[6] == pytest.approx(300 * region)  # five people on the map say nothing about a change


def test_a_region_without_towns_follows_its_own_change(small):
    assert counting.moved(*small, 2030)[3] == pytest.approx(5000 * 1.1)


def test_a_year_between_two_maps(small):
    region = (1400 + 1000 + 23) / (1000 + 1000 + 5)
    assert counting.moved(*small, 2027)[4] == pytest.approx(1000 * region ** (2 / 3) * 1.4 ** (1 / 3))


def test_the_people_on_the_map_are_in_the_library():
    maps = counting.on_map(2025)
    assert len(maps) == len(places.table()) + 1 and (maps >= 0).all()
    assert maps.sum() == pytest.approx(8.19e9, rel=0.01)
    assert counting.on_map(1975).sum() == pytest.approx(4.07e9, rel=0.02)


def test_whole_places_need_no_internet(store, zakopane):
    t = places.table()
    assert counting.whole(zakopane, int(t.people_year[zakopane])).to_dict() == {zakopane: t.people[zakopane]}
    poland = counting.whole(places.pick(country="Poland"), 2030)
    assert 35e6 < poland.sum() < 39e6 and len(poland) > 2400
    austria = places.pick(country="Austria")
    assert counting.whole(austria, 2025)[austria] == pytest.approx(9e6, rel=0.05)
    assert store.asked == 0


@pytest.mark.parametrize("year", [2025, 2030])
def test_an_area_around_a_town_has_the_people_of_the_town(store, zakopane, year):
    cells = squares_of(zakopane)
    store.put(year, dict.fromkeys(cells, counting.on_map(year)[zakopane] / len(cells)))
    people = counting.area(box_around(cells), year, size=1000)
    assert people[zakopane] == pytest.approx(counting.whole(zakopane, year)[zakopane], rel=1e-6)
    assert people.sum() == pytest.approx(people[zakopane], rel=1e-6)  # nobody lives in the squares of the neighbours


def test_a_part_of_a_town_has_a_part_of_its_people(store, zakopane):
    cells = squares_of(zakopane)
    store.put(2025, dict.fromkeys(cells, counting.on_map(2025)[zakopane] / len(cells)))
    middle = int(np.median([r for _, r in cells]))  # cut along a parallel, which is a straight line on this map
    north = [(c, r) for c, r in cells if r < middle]
    lat = float(projection.to_lonlat(np.array([0.0]), np.array([projection.NORTH - middle * 1000.0]))[1][0])
    ring = box_around(cells)[0][0]
    upper = shapes.polygons(box(ring[:, 0].min(), lat, ring[:, 0].max(), ring[:, 1].max()))
    whole = counting.whole(zakopane, 2025)[zakopane]
    assert counting.area(upper, 2025, size=1000)[zakopane] == pytest.approx(whole * len(north) / len(cells), rel=1e-3)


def test_the_finer_map_gives_the_same_town(store, zakopane):
    cells = squares_of(zakopane)
    store.put(2025, finer(dict.fromkeys(cells, counting.on_map(2025)[zakopane] / len(cells))), size=100)
    people = counting.area(box_around(cells), 2025, size=100)
    assert people[zakopane] == pytest.approx(counting.whole(zakopane, 2025)[zakopane], rel=1e-6)
    assert people.sum() == pytest.approx(people[zakopane], rel=1e-6)


def test_only_very_large_areas_use_the_coarse_map():
    assert counting.best_size(shapes.polygons(box(19.9, 49.25, 20.1, 49.35))) == 100
    assert counting.best_size(shapes.polygons(box(19, 49, 21, 50))) == 100  # 16,000 km²
    assert counting.best_size(shapes.polygons(box(14, 49, 24, 55))) == 1000  # all of Poland


def test_an_area_that_ends_at_the_sea_keeps_its_people(store):
    """At the coast a square of 1 km is half water, but everybody in it lives on the land."""
    town = places.pick("Cirò Marina", "Italy")
    cells = squares_of(town)
    coast = max(c for c, _ in cells)  # the squares in this column are land in the west and sea in the east
    each = counting.on_map(2025)[town] / len(cells)
    store.put(2025, dict.fromkeys(cells, each))
    fine = {cell: people for cell, people in finer(dict.fromkeys(cells, each)).items() if cell[0] < coast * 10 + 5}
    for c, r in cells:
        if c == coast:  # the people of the water half live on the land half
            fine.update({(c * 10 + i, r * 10 + j): each / 50 for i in range(5) for j in range(10)})
    store.put(2025, fine, size=100)
    west, south, east, north = edges(cells)
    shore = projection.to_lonlat(np.full(2, projection.WEST + coast * 1000 + 500.0), projection.NORTH - np.array([min(r for _, r in cells), max(r for _, r in cells) + 1]) * 1000.0)
    area = Polygon([(west - 0.6, south), (shore[0][1], shore[1][1]), (shore[0][0], shore[1][0]), (west - 0.6, north)])
    people = counting.area(shapes.polygons(area), 2025)
    assert people[town] == pytest.approx(counting.whole(town, 2025)[town], rel=0.005)


def test_nobody_at_sea(store):
    store.put(2025, {(10, 10): 5.0})
    assert counting.area(shapes.polygons(box(-150, -1, -140, 1)), 2025, size=1000).empty


def test_people_beside_every_country_are_kept(store):
    x, y = projection.to_map(np.array([-150.0]), np.array([0.0]))  # the middle of the Pacific
    cell = (int((x[0] - projection.WEST) // 1000), int((projection.NORTH - y[0]) // 1000))
    store.put(2025, {cell: 5.0})
    assert counting.area(shapes.polygons(box(-151, -1, -149, 1)), 2025, size=1000).to_dict() == {0: 5.0}
