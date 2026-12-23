"""Route options from OSRM.

OSRM returns the fastest route and sometimes one alternative. The brief asks for
three options, so when OSRM gives fewer, extra routes are built by sending the
truck through a detour point to the left or right of the direct line. Detours
that are much slower, or that follow almost the same roads as a route already
chosen, are thrown away.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from .errors import PlanningError, UpstreamError
from .geo import METERS_PER_MILE, destination_point, haversine_miles, initial_bearing, midpoint
from .http import get_json
from .path import RoutePath

logger = logging.getLogger(__name__)

CACHE_SECONDS = 15 * 60
# Detour points sit at these fractions of the straight-line distance, left (+)
# and right (-) of the midpoint.
DETOUR_OFFSETS = (0.15, -0.15, 0.30, -0.30)
MAX_SLOWDOWN = 1.6  # a detour may be at most 60% slower than the fastest route
MAX_OVERLAP = 0.8  # share of a candidate's road cells already used by a chosen route
# OSRM moves each requested point to the nearest road it can route on. If that
# road is this far away, the place is not reachable by truck (for example, it is
# across an ocean) and the answer would be a route to somewhere else.
MAX_SNAP_MILES = 25

LatLon = tuple[float, float]


@dataclass(frozen=True)
class RouteOption:
    name: str
    path: RoutePath


def _parse_route(raw: dict) -> RouteOption:
    coords = [(lon, lat) for lon, lat in raw["geometry"]["coordinates"]]
    meters, seconds, names = [], [], []
    for leg in raw["legs"]:
        meters.extend(leg["annotation"]["distance"])
        seconds.extend(leg["annotation"]["duration"])
        for name in (leg.get("summary") or "").split(", "):
            if name and name not in names:
                names.append(name)

    # Segment times leave out turn costs, so scale them to the route total, then
    # stretch for a truck.
    raw_total = sum(seconds) or 1.0
    scale = raw["duration"] / raw_total * settings.TRUCK_DURATION_FACTOR
    path = RoutePath(
        coords,
        [m / METERS_PER_MILE for m in meters],
        [s * scale for s in seconds],
    )
    return RouteOption(name=", ".join(names[:3]) or "Unnamed roads", path=path)


def _fetch(points: list[LatLon], alternatives: bool) -> list[RouteOption]:
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    status, body = get_json(
        f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}",
        {
            "alternatives": "3" if alternatives else "false",
            "overview": "full",
            "geometries": "geojson",
            "annotations": "duration,distance",
            "steps": "true",  # needed for the road-name summary of each leg
        },
        service="routing",
        timeout=45,
    )
    if status != 200 or body.get("code") != "Ok":
        if body.get("code") in {"NoRoute", "NoSegment"}:
            raise PlanningError("No drivable route was found between these two places.")
        raise UpstreamError("The routing service could not plan this trip.")
    for waypoint in (body["waypoints"][0], body["waypoints"][-1]):
        if waypoint["distance"] / METERS_PER_MILE > MAX_SNAP_MILES:
            raise PlanningError("No drivable route was found between these two places.")
    return [_parse_route(r) for r in body["routes"]]


def _road_cells(path: RoutePath, cell_miles: float) -> set[tuple[int, int]]:
    """Coarse fingerprint of the roads a route uses, to compare two routes."""
    cell_deg = cell_miles / 69.0
    cells = set()
    mile = 0.0
    while mile <= path.total_miles:
        p = path.at_mile(mile)
        cells.add((round(p.lat / cell_deg), round(p.lon / cell_deg)))
        mile += cell_miles / 2
    return cells


def _detour_points(origin: LatLon, destination: LatLon) -> list[LatLon]:
    distance = haversine_miles(*origin, *destination)
    mid = midpoint(*origin, *destination)
    bearing = initial_bearing(*origin, *destination)
    points = []
    for offset in DETOUR_OFFSETS:
        side = bearing + (90 if offset > 0 else -90)
        points.append(destination_point(*mid, side, abs(offset) * distance))
    return points


def _safe_detour(origin: LatLon, via: LatLon, destination: LatLon) -> list[RouteOption]:
    try:
        return _fetch([origin, via, destination], alternatives=False)
    except (PlanningError, UpstreamError) as exc:
        logger.info("Detour via %s skipped: %s", via, exc)
        return []


def find_route_options(origin: LatLon, destination: LatLon) -> list[RouteOption]:
    """Up to three distinct routes, fastest first. Points are (lat, lon)."""
    if haversine_miles(*origin, *destination) < 0.5:
        raise PlanningError("Origin and destination are the same place.")

    key = "routes:{:.4f},{:.4f}:{:.4f},{:.4f}:{}".format(
        *origin, *destination, settings.TRUCK_DURATION_FACTOR
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    wanted = settings.ROUTE_OPTION_COUNT
    candidates = _fetch([origin, destination], alternatives=True)
    if len(candidates) < wanted:
        with ThreadPoolExecutor(max_workers=2) as pool:
            detours = pool.map(
                lambda via: _safe_detour(origin, via, destination),
                _detour_points(origin, destination),
            )
            for found in detours:
                candidates.extend(found)

    candidates.sort(key=lambda option: option.path.total_seconds)
    fastest = candidates[0].path
    cell_miles = max(fastest.total_miles / 300, 0.1)

    chosen: list[RouteOption] = []
    chosen_cells: list[set] = []
    for option in candidates:
        if option.path.total_seconds > fastest.total_seconds * MAX_SLOWDOWN:
            continue
        cells = _road_cells(option.path, cell_miles)
        if any(len(cells & other) / len(cells) > MAX_OVERLAP for other in chosen_cells):
            continue
        chosen.append(option)
        chosen_cells.append(cells)
        if len(chosen) == wanted:
            break

    cache.set(key, chosen, CACHE_SECONDS)
    return chosen
