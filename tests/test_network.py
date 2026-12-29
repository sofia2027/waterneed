"""Answers from the real map. They need the internet: python -m pytest -m network"""

import pytest

import waterneed as wn
from waterneed import counting, places, population, shapes

pytestmark = pytest.mark.network
GARDA = (10.50, 45.42, 10.90, 45.92)


def test_the_towns_around_lake_garda():
    need = wn.need(box=GARDA)
    assert 290_000 < need.people < 320_000 and 60 < len(need.towns) < 70
    assert 300 < need.litres < 400  # many guests, all tap water
    assert need.towns.name[0] in ("Verona", "Desenzano del Garda", "Bussolengo", "Riva del Garda")


def test_the_map_of_100_m_and_the_map_of_1_km_agree():
    area = shapes.polygons(shapes.from_box(GARDA))
    fine, coarse = (counting.area(area, 2025, size).sum() for size in (100, 1000))
    assert fine == pytest.approx(coarse, rel=0.01)


def test_the_map_of_the_library_is_the_real_one():
    """The people of a country on the map, read again, against the numbers in the library."""
    luxembourg = places.pick(country="Luxembourg")
    found = counting.area(shapes.polygons(shapes.from_box((5.6, 49.4, 6.6, 50.25))), 2020, 1000)
    assert found[luxembourg] == pytest.approx(counting.on_map(2020)[luxembourg], rel=0.001)


def test_the_two_sides_of_180_degrees():
    population.forget()
    assert 850_000 < wn.people(box=(176.5, -19.5, -178.5, -15.5)) < 1_050_000  # Fiji
