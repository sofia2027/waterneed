import numpy as np
import pytest

from waterneed import projection


def test_known_points():
    # Made with PROJ 9 (ESRI:54009): Zakopane, Quito, Auckland and Alert in the far north of Canada.
    lon, lat = [19.95, -78.5, 174.76, -62.35], [49.30, -0.2, -36.85, 82.5]
    x, y = projection.to_map(lon, lat)
    np.testing.assert_allclose(x, [1531291.5, -7867456.6, 15252259.0, -1687927.4], atol=0.5)
    np.testing.assert_allclose(y, [5799971.4, -24729.0, -4434356.6, 8684751.7], atol=0.5)


def test_there_and_back():
    lon, lat = np.meshgrid(np.linspace(-179.9, 179.9, 41), np.linspace(-89.5, 89.5, 41))
    lon2, lat2 = projection.to_lonlat(*projection.to_map(lon, lat))
    np.testing.assert_allclose(lon2, lon, atol=1e-6)
    np.testing.assert_allclose(lat2, lat, atol=1e-6)


def test_poles_and_corners():
    x, y = projection.to_map([0, 45, 180], [90, -90, 0])
    top = np.sqrt(2) * 6378137
    np.testing.assert_allclose(y, [top, -top, 0], atol=0.01)
    np.testing.assert_allclose(x, [0, 0, 2 * top], atol=0.01)


def test_outside_the_world_is_nan():
    lon, lat = projection.to_lonlat([18_000_000.0], [8_000_000.0])  # a corner of the map file, no place on Earth
    assert np.isnan(lon[0]) and np.isnan(lat[0])


@pytest.mark.parametrize("lon, lat", [(500_000, 5_400_000), (10, 95)])
def test_metres_instead_of_degrees(lon, lat):
    with pytest.raises(ValueError, match="degrees"):
        projection.to_map(lon, lat)
