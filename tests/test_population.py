import numpy as np
import pytest

from waterneed import population


def test_reads_the_right_squares_across_tiles(store):
    store.put(2025, {(511, 511): 1.0, (512, 511): 2.0, (511, 512): 3.0, (512, 512): 4.5})
    people = population.people_in(510, 510, 4, 3, year=2025)
    np.testing.assert_array_equal(people, [[0, 0, 0, 0], [0, 1, 2, 0], [0, 3, 4.5, 0]])


def test_sea_and_empty_tiles_are_zero(store):
    store.put(2025, {(100, 100): 7.0})
    assert population.people_in(0, 0, 200, 200, year=2025).sum() == 7.0  # the rest of this tile is sea (-200)
    assert population.people_in(5000, 5000, 600, 600, year=2025).sum() == 0.0  # these tiles don't exist


def test_beyond_the_edge_of_the_map_is_zero(store):
    store.put(2025, {(0, 0): 5.0, (36_081, 17_999): 6.0})
    assert population.people_in(-3, -2, 5, 4, year=2025).tolist() == [[0] * 5, [0] * 5, [0, 0, 0, 5, 0], [0] * 5]
    assert population.people_in(36_080, 17_998, 4, 4, year=2025).sum() == 6.0


def test_a_year_between_two_maps(store):
    store.put(2020, {(10, 10): 100.0})
    store.put(2025, {(10, 10): 200.0, (11, 10): 50.0})
    assert population.people_in(10, 10, 2, 1, year=2022).tolist() == [[140.0, 20.0]]
    assert population.people_in(10, 10, 2, 1, year=2020).tolist() == [[100.0, 0.0]]


def test_the_100_metre_map(store):
    store.put(2025, {(200_000, 60_000): 3.0, (200_001, 60_000): 4.0}, size=100)
    assert population.people_in(200_000, 60_000, 2, 1, year=2025, size=100).tolist() == [[3.0, 4.0]]
    assert store.sent < 200_000  # its list of tiles alone has 3 MB


def test_tiles(store):
    store.put(2025, {(513, 0): 3.0, (0, 1024): 4.0})
    found = {key: people.sum() for key, people in population.tiles([(1, 0), (0, 2), (5, 5)], year=2025)}
    assert found == {(1, 0): 3.0, (0, 2): 4.0, (5, 5): 0.0}


def test_nothing_is_loaded_twice(store):
    store.put(2025, {(10, 10): 1.0})
    population.people_in(10, 10, 1, 1, year=2025)
    before = store.asked
    population.people_in(9, 9, 5, 5, year=2025)
    assert store.asked == before


def test_the_lists_of_many_rows_are_one_question(store):
    cells = {(x * 512, y * 512): 1.0 for x in range(300, 303) for y in range(100, 105)}
    store.put(2025, cells, size=100)
    found = dict(population.tiles([(x // 512, y // 512) for x, y in cells], year=2025, size=100))
    assert len(found) == 15 and sum(people.sum() for people in found.values()) == 15
    assert store.asked == 1 + 2 + 15  # the beginning of the file, where the tiles are and how long they are, the tiles


@pytest.mark.parametrize("year", [1974, 2031, "2025", None, 2020.5, True])
def test_years_without_a_map(store, year):
    with pytest.raises(ValueError, match="1975 to 2030"):
        population.people_in(0, 0, 1, 1, year=year)


@pytest.mark.parametrize("trouble", ["busy", "hangs up", "half an answer", "garbage", "whole file"])
def test_a_store_in_trouble_gives_a_clear_error(store, trouble):
    store.put(2025, {(10_000, 5_000): 1.0})
    store.trouble = trouble
    with pytest.raises(population.MapError, match="population map"):
        population.people_in(10_000, 5_000, 1, 1, year=2025)


@pytest.mark.parametrize("trouble", ["busy", "hangs up", "half an answer"])
def test_a_short_trouble_is_no_problem(store, trouble):
    store.put(2025, {(10, 10): 1.0})
    store.trouble, store.healthy_after = trouble, 2
    assert population.people_in(10, 10, 1, 1, year=2025).sum() == 1.0


def test_no_internet(store, monkeypatch):
    monkeypatch.setattr(population, "STORE", "http://127.0.0.1:9")  # nobody answers there
    monkeypatch.setattr(population, "TRIES", 1)
    with pytest.raises(population.MapError, match="online"):
        population.people_in(10, 10, 1, 1, year=2025)
