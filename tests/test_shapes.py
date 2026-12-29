import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box

from waterneed import projection, shapes


def km2(shape, size=1000):
    return sum(share.sum() for _, share in shapes.cover(shapes.polygons(shape), size)) * (size / 1000) ** 2


def true_km2(west, south, east, north):
    return (projection.RADIUS / 1000) ** 2 * np.radians(east - west) * (np.sin(np.radians(north)) - np.sin(np.radians(south)))


def grid(shape, size=1000):
    """All tiles of a shape as {(column, row): share} of the squares that it touches."""
    out = {}
    for (x, y), share in shapes.cover(shapes.polygons(shape), size):
        for r, c in zip(*np.nonzero(share)):
            out[x * 512 + c, y * 512 + r] = share[r, c]
    return out


@pytest.mark.parametrize("edges", [(5, 51, 6, 52), (-71, -34, -70, -33), (0, -1, 1, 1), (-179, 60, -150, 71)])
def test_the_area_is_right(edges):
    assert km2(box(*edges)) == pytest.approx(true_km2(*edges), rel=0.001)


def test_small_areas_at_100_metres():
    edges = (5.70, 51.93, 5.80, 51.98)
    assert km2(box(*edges), 100) == pytest.approx(true_km2(*edges), rel=0.002)


def test_a_square_that_is_partly_inside():
    # A box from the middle of the square (18100, 3000) to the middle of the square two columns further.
    x = projection.WEST + np.array([18_100.5, 18_102.5]) * 1000
    y = projection.NORTH - np.array([3000.2, 3001.0]) * 1000
    lon, lat = projection.to_lonlat(x, y)
    shares = grid(box(lon[0], lat[1], lon[1], lat[0]))
    assert [round(float(shares[c, 3000]), 1) for c in (18_100, 18_101, 18_102)] == [0.4, 0.8, 0.4]  # 0.8 of the height


def test_a_hole_is_left_out():
    with_hole = Polygon([(5, 51), (7, 51), (7, 53), (5, 53)], [[(5.5, 51.5), (6.5, 51.5), (6.5, 52.5), (5.5, 52.5)]])
    assert km2(with_hole) == pytest.approx(true_km2(5, 51, 7, 53) - true_km2(5.5, 51.5, 6.5, 52.5), rel=0.001)


def test_the_direction_of_the_points_does_not_matter():
    ring = [(5, 51), (7, 51), (6, 53)]
    assert grid(Polygon(ring)) == grid({"type": "Polygon", "coordinates": [ring[::-1]]})


def test_parts_that_overlap_count_once():
    twice = {"type": "GeometryCollection", "geometries": [box(5, 51, 6, 52).__geo_interface__, box(5.5, 51, 6.5, 52).__geo_interface__]}
    assert km2(twice) == pytest.approx(true_km2(5, 51, 6.5, 52), rel=0.001)


def test_all_common_kinds_of_shapes():
    parts = MultiPolygon([box(5, 51, 5.5, 52), box(6, 51, 6.5, 52)])
    expected = grid(parts)
    feature = {"type": "Feature", "properties": {}, "geometry": parts.__geo_interface__}
    frame = gpd.GeoDataFrame({"name": ["a", "b"]}, geometry=list(parts.geoms), crs=4326)
    height = {"type": "MultiPolygon", "coordinates": [[[(x, y, 12.5) for x, y in p.exterior.coords]] for p in parts.geoms]}
    row = gpd.GeoDataFrame({"name": ["both"]}, geometry=[parts], crs=4326).iloc[0]
    for shape in (feature, {"type": "FeatureCollection", "features": [feature]}, frame, frame.geometry, height, row):
        assert grid(shape) == expected


def test_a_table_in_metres_is_changed_to_degrees():
    frame = gpd.GeoDataFrame(geometry=[box(5, 51, 6, 52).segmentize(0.01)], crs=4326)
    assert km2(frame.to_crs(32631)) == pytest.approx(km2(frame), rel=0.001)


def test_across_180_degrees():
    both = km2(box(178, -20, 180, -15)) + km2(box(-180, -20, -178, -15))
    assert km2(box(178, -20, 182, -15)) == pytest.approx(both, rel=1e-6)
    assert km2(box(-182, -20, -178, -15)) == pytest.approx(both, rel=1e-6)


def test_all_the_way_round():
    assert km2(box(-180, 48, 180, 50)) == pytest.approx(true_km2(-180, 48, 180, 50), rel=0.001)
    assert km2(box(-180, 88, 180, 90)) == pytest.approx(true_km2(-180, 88, 180, 89.1), rel=0.01)  # the map ends at 89.1 degrees


@pytest.mark.parametrize("shape, words", [
    (box(500_000, 5_600_000, 510_000, 5_610_000), "metres"),
    (Polygon([(179, -19), (-179, -19), (-179, -16), (179, -16)]), "180"),
    (Point(5, 51), "area"),
    (LineString([(5, 51), (6, 52)]), "area"),
    (Polygon(), "empty"),
    ({"type": "FeatureCollection", "features": []}, "empty"),
    ({"type": "Polygon", "coordinates": [[(5, 51), (6, float("nan")), (6, 52), (5, 51)]]}, "numbers"),
])
def test_shapes_that_can_not_work(shape, words):
    with pytest.raises(ValueError, match=words):
        shapes.polygons(shape)


@pytest.mark.parametrize("thing", [12, [5, 51, 6, 52], {"west": 5}, None])
def test_things_that_are_no_shape(thing):
    with pytest.raises(TypeError, match="GeoJSON"):
        shapes.polygons(thing)


def test_boxes():
    assert km2(shapes.from_box((5, 51, 6, 52))) == pytest.approx(true_km2(5, 51, 6, 52), rel=0.001)
    assert km2(shapes.from_box((178, -20, -178, -15))) == pytest.approx(true_km2(178, -20, 182, -15), rel=0.001)


@pytest.mark.parametrize("edges, words", [
    ((5, 52, 6, 51), "south"), ((5, 51, 5, 52), "west"), ((5, 51, 6), "four"), ("5,51,6,52", "four"),
    ((500_000, 5_600_000, 510_000, 5_610_000), "metres"), ((5, 51, "a", 52), "numbers"), ((5, 51, float("nan"), 52), "numbers"),
])
def test_boxes_that_can_not_work(edges, words):
    with pytest.raises(ValueError, match=words):
        shapes.from_box(edges)


def test_a_latitude_beyond_the_pole_is_not_called_metres():
    with pytest.raises(ValueError, match="latitudes from -90 to 90") as problem:
        shapes.from_box((5, 80, 6, 91))
    assert "(6, 91)" in str(problem.value) and "metres" not in str(problem.value)


def test_four_numbers_are_a_box():
    with pytest.raises(TypeError, match=r"box=\(west, south, east, north\)"):
        shapes.polygons((5, 51, 6, 52))
