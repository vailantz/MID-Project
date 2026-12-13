"""Candidate grid for Lisbon. Distances and cutoffs use unrounded metres."""

from collections import defaultdict
from math import asin, cos, floor, radians, sin, sqrt


def distance(a, b, c, d):
    dy, dx = radians(c - a), radians(d - b)
    h = sin(dy / 2) ** 2 + cos(radians(a)) * cos(radians(c)) * sin(dx / 2) ** 2
    return 12742017.6 * asin(sqrt(min(1, h)))


def cells(rows):
    for key, lat, lon in rows:
        if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
            yield floor(lat * 200), floor(lon * 150), key, lat, lon


def pairs(listings, venues, radius):
    # At Lisbon latitudes a 500 m displacement spans < .005 latitude and < 1/150 longitude.
    grid = defaultdict(list)
    for i, j, key, a, b in cells(venues):
        grid[i, j].append((key, a, b))
    for i, j, key, a, b in cells(listings):
        if not (36 <= a <= 42 and -10 <= b <= -6):
            continue
        for y in range(i - 1, i + 2):
            for x in range(j - 1, j + 2):
                for other, c, d in grid.get((y, x), ()):
                    metres = distance(a, b, c, d)
                    if metres < radius:
                        yield key, other, metres
