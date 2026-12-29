import numpy as np
import pytest
from shapely.geometry import box

from waterneed import counting, places, projection, shapes, squares


def squares_of(place):
    """All squares of a place, as a list of (column, row)."""
    out = []
    for x, y in squares.tiles_with([place]):
        rows, cols = np.nonzero(squares.tile(x, y) == place)
        out += [(x * 512 + int(c), y * 512 + int(r)) for r, c in zip(rows, cols)]
    return out


def box_around(cells):
    """A box in degrees that holds these squares, and more around them."""
    cols, rows = np.array(cells).T
    lon, lat = projection.to_lonlat(projection.WEST + np.array([cols.min(), cols.max() + 1, cols.min(), cols.max() + 1]) * 1000,
                                    projection.NORTH - np.array([rows.min(), rows.min(), rows.max() + 1, rows.max() + 1]) * 1000)
    return shapes.polygons(shapes.from_box((lon.min(), lat.min(), lon.max(), lat.max())))


@pytest.fixture
def zakopane():
    return places.pick("Zakopane", "Poland")


def test_an_official_count_of_the_same_year_needs_no_map(store, zakopane):
    t = places.table()
    count = counting.whole(zakopane, int(t.people_year[zakopane]))
    assert count.to_dict() == {zakopane: t.people[zakopane]}
    assert store.asked == 0


def test_a_count_moves_with_the_map(store, zakopane):
    t, cells = places.table(), squares_of(zakopane)
    share = t.on_map[zakopane] / len(cells)
    store.put(2025, dict.fromkeys(cells, share))
    store.put(2030, dict.fromkeys(cells, share * 1.1))
    assert t.people_year[zakopane] == 2025
    assert counting.whole(zakopane, 2030)[zakopane] == pytest.approx(t.people[zakopane] * 1.1)
    assert counting.whole(zakopane, 2029)[zakopane] == pytest.approx(t.people[zakopane] * 1.08)


def test_a_country_without_a_count_takes_the_map(store):
    austria = places.pick(country="Austria")
    cells = squares_of(austria)[:1000]
    store.put(2025, dict.fromkeys(cells, 9.0))
    assert counting.whole(austria, 2025).to_dict() == {austria: 9000.0}


def test_an_area_around_a_town_has_the_people_of_the_town(store, zakopane):
    t, cells = places.table(), squares_of(zakopane)
    store.put(2025, dict.fromkeys(cells, t.on_map[zakopane] / len(cells)))
    people = counting.area(box_around(cells), 2025, size=1000)
    assert people[zakopane] == pytest.approx(t.people[zakopane], rel=1e-3)
    assert people.sum() == pytest.approx(t.people[zakopane], rel=1e-3)  # nobody lives in the squares of the neighbours


def test_a_part_of_a_town_has_a_part_of_its_people(store, zakopane):
    t, cells = places.table(), squares_of(zakopane)
    store.put(2025, dict.fromkeys(cells, t.on_map[zakopane] / len(cells)))
    middle = int(np.median([r for _, r in cells]))  # cut along a parallel, which is a straight line on this map
    north = [(c, r) for c, r in cells if r < middle]
    lat = float(projection.to_lonlat(np.array([0.0]), np.array([projection.NORTH - middle * 1000.0]))[1][0])
    ring = box_around(cells)[0][0]
    upper = shapes.polygons(box(ring[:, 0].min(), lat, ring[:, 0].max(), ring[:, 1].max()))
    assert counting.area(upper, 2025, size=1000)[zakopane] == pytest.approx(t.people[zakopane] * len(north) / len(cells), rel=1e-3)


def test_the_finer_map_gives_the_same_town(store, zakopane):
    t, cells = places.table(), squares_of(zakopane)
    small = {(c * 10 + i, r * 10 + j): t.on_map[zakopane] / len(cells) / 100 for c, r in cells for i in range(10) for j in range(10)}
    store.put(2025, small, size=100)
    people = counting.area(box_around(cells), 2025, size=100)
    assert people[zakopane] == pytest.approx(t.people[zakopane], rel=1e-3)
    assert people.sum() == pytest.approx(t.people[zakopane], rel=1e-3)


def test_small_areas_use_the_finer_map():
    assert counting.best_size(shapes.polygons(box(19.9, 49.25, 20.1, 49.35))) == 100
    assert counting.best_size(shapes.polygons(box(19, 49, 21, 50))) == 1000


def test_nobody_at_sea(store):
    store.put(2025, {(10, 10): 5.0})
    assert counting.area(shapes.polygons(box(-150, -1, -140, 1)), 2025, size=1000).empty


def test_people_beside_every_country_are_kept(store):
    x, y = projection.to_map(np.array([-150.0]), np.array([0.0]))  # the middle of the Pacific
    cell = (int((x[0] - projection.WEST) // 1000), int((projection.NORTH - y[0]) // 1000))
    store.put(2025, {cell: 5.0})
    assert counting.area(shapes.polygons(box(-151, -1, -149, 1)), 2025, size=1000).to_dict() == {0: 5.0}
