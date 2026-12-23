"""A route as a measured line: every vertex knows its mile and its drive time."""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from typing import Sequence


@dataclass(frozen=True)
class PathPoint:
    lat: float
    lon: float
    mile: float
    seconds: float


class RoutePath:
    """Route geometry with cumulative miles and seconds at each vertex.

    `coords` are (lon, lat) pairs. `segment_miles[i]` and `segment_seconds[i]`
    describe the stretch between vertex i and vertex i + 1.
    """

    def __init__(
        self,
        coords: Sequence[tuple[float, float]],
        segment_miles: Sequence[float],
        segment_seconds: Sequence[float],
    ):
        if len(coords) < 2:
            raise ValueError("A route needs at least two points.")
        if not (len(segment_miles) == len(segment_seconds) == len(coords) - 1):
            raise ValueError("Segment data does not match the route geometry.")
        self.coords = list(coords)
        self.cum_miles = [0.0, *accumulate(segment_miles)]
        self.cum_seconds = [0.0, *accumulate(segment_seconds)]

    @property
    def total_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def total_seconds(self) -> float:
        return self.cum_seconds[-1]

    def at_mile(self, mile: float) -> PathPoint:
        """Position and elapsed drive time at a distance along the route."""
        mile = min(max(mile, 0.0), self.total_miles)
        i = min(max(bisect_right(self.cum_miles, mile) - 1, 0), len(self.coords) - 2)
        span = self.cum_miles[i + 1] - self.cum_miles[i]
        t = (mile - self.cum_miles[i]) / span if span > 0 else 0.0
        (lon1, lat1), (lon2, lat2) = self.coords[i], self.coords[i + 1]
        return PathPoint(
            lat=lat1 + (lat2 - lat1) * t,
            lon=lon1 + (lon2 - lon1) * t,
            mile=mile,
            seconds=self.cum_seconds[i] + (self.cum_seconds[i + 1] - self.cum_seconds[i]) * t,
        )

    def slice_coords(self, start: float, end: float, min_step: float) -> list[list[float]]:
        """Geometry between two miles as [lon, lat] pairs, thinned for display.

        Vertices closer than `min_step` miles to the previous kept vertex are
        dropped. The exact start and end points are always included.
        """
        first, last = self.at_mile(start), self.at_mile(end)
        out = [[round(first.lon, 5), round(first.lat, 5)]]
        last_kept = first.mile
        lo = bisect_right(self.cum_miles, first.mile)
        hi = bisect_right(self.cum_miles, last.mile)
        for i in range(lo, hi):
            mile = self.cum_miles[i]
            if mile - last_kept >= min_step and last.mile - mile >= min_step:
                lon, lat = self.coords[i]
                out.append([round(lon, 5), round(lat, 5)])
                last_kept = mile
        out.append([round(last.lon, 5), round(last.lat, 5)])
        return out


def checkpoint_miles(total_miles: float, interval: float) -> list[float]:
    """Miles at which weather is sampled: the start, every `interval`, and the end.

    A regular mark that lands within 5% of an interval from the destination is
    skipped so the last two checkpoints are not on top of each other.
    """
    if interval <= 0:
        raise ValueError("Sampling interval must be positive.")
    marks = [0.0]
    mile = interval
    while mile < total_miles - interval * 0.05:
        marks.append(mile)
        mile += interval
    if total_miles > 0:
        marks.append(total_miles)
    return marks
