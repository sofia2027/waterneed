"""From degrees to the metres of the population map and back.

The map of the Global Human Settlement Layer is drawn in the Mollweide projection (ESRI:54009).
Every square of it has the same area, wherever it lies.
"""

import numpy as np

RADIUS = 6378137.0  # metres
WEST, NORTH = -18_041_000.0, 9_000_000.0  # the corner of the map files, in metres
COLUMNS, ROWS = 36_082, 18_000  # squares of 1 km


def to_map(lon, lat):
    """Metres east and north on the map, from degrees."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    if (np.abs(lon) > 180.0000001).any() or (np.abs(lat) > 90.0000001).any():
        raise ValueError("Longitudes go from -180 to 180 degrees and latitudes from -90 to 90 degrees. Yours look like metres.")
    lon, lat = np.radians(lon), np.radians(np.clip(lat, -90, 90))
    angle = lat.copy()
    for _ in range(40):  # Newton's method, slow only at the poles
        slope = 2 + 2 * np.cos(2 * angle)
        step = (2 * angle + np.sin(2 * angle) - np.pi * np.sin(lat)) / np.where(slope > 1e-12, slope, np.inf)
        angle = angle - step
        if np.abs(step).max(initial=0) < 1e-12:
            break
    return 2 * np.sqrt(2) / np.pi * RADIUS * lon * np.cos(angle), np.sqrt(2) * RADIUS * np.sin(angle)


def to_lonlat(x, y):
    """Degrees, from metres on the map. Not a number where the map file has no place on Earth."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    with np.errstate(invalid="ignore", divide="ignore"):
        angle = np.arcsin(y / (np.sqrt(2) * RADIUS))
        lat = np.degrees(np.arcsin((2 * angle + np.sin(2 * angle)) / np.pi))
        lon = np.degrees(np.pi * x / (2 * np.sqrt(2) * RADIUS * np.cos(angle)))
    outside = ~(np.abs(lon) <= 180.0000001)
    return np.where(outside, np.nan, lon), np.where(outside, np.nan, lat)
