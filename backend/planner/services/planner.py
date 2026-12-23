"""Builds the full trip plan: routes, checkpoints, risk, recommendation, heatmap."""

import math
from datetime import datetime, timedelta, timezone

from django.conf import settings

from . import routing, weather
from .geo import haversine_miles
from .geocoding import Place
from .path import PathPoint, RoutePath, checkpoint_miles
from .recommend import build_segments, explain, rank, summarize
from .risk import RiskLevel, assess, intensity

ROUTE_IDS = "ABC"
# Where along each route its map label sits, so labels of routes that share a
# midpoint do not cover each other.
LABEL_FRACTIONS = (0.5, 0.38, 0.62)
# Heatmap blob radius as a share of the longest route, with limits in miles.
HEAT_RADIUS_SHARE = 0.035
HEAT_RADIUS_LIMITS = (1.0, 60.0)
HEAT_SPACING = 0.6  # distance between heat points, in radii


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _heat_points(paths: list[RoutePath], radius: float) -> list[tuple[float, float]]:
    """Evenly spaced points along every route, without doubling up where routes overlap."""
    spacing = radius * HEAT_SPACING
    points: list[tuple[float, float]] = []
    for path in paths:
        from_other_routes = list(points)
        steps = max(1, math.ceil(path.total_miles / spacing))
        for k in range(steps + 1):
            p = path.at_mile(path.total_miles * k / steps)
            if all(haversine_miles(p.lat, p.lon, lat, lon) >= spacing * 0.9 for lat, lon in from_other_routes):
                points.append((p.lat, p.lon))
    return points


def _checkpoint(index: int, point: PathPoint, eta: datetime, forecast, load_lb: float) -> tuple[dict, RiskLevel | None]:
    conditions = forecast.at(eta) if forecast else None
    data = {
        "index": index,
        "mile": round(point.mile, 1),
        "lat": round(point.lat, 5),
        "lon": round(point.lon, 5),
        "eta": _iso(eta),
        "weather": None,
        "risk": None,
    }
    if conditions is None:
        return data, None

    result = assess(conditions, load_lb)
    data["weather"] = {
        "wind_mph": round(conditions.wind_mph, 1),
        "gust_mph": None if conditions.gust_mph is None else round(conditions.gust_mph, 1),
        "rain_in_hr": round(conditions.rain_in_hr, 3),
        "snow_in_hr": round(conditions.snow_in_hr, 2),
    }
    data["risk"] = {
        "level": int(result.level),
        "label": result.level.label,
        "wind_level": int(result.wind),
        "rain_level": int(result.rain),
        "snow_level": int(result.snow),
        "load_rule_applied": result.load_rule_applied,
        "reasons": result.reasons,
    }
    return data, result.level


def build_plan(
    origin: Place,
    destination: Place,
    departure: datetime,
    load_lb: float,
    interval_miles: int,
) -> dict:
    options = routing.find_route_options((origin.lat, origin.lon), (destination.lat, destination.lon))
    paths = [option.path for option in options]

    # 1. Where weather is needed: every checkpoint of every route, plus heatmap points.
    route_points = [
        [path.at_mile(mile) for mile in checkpoint_miles(path.total_miles, interval_miles)]
        for path in paths
    ]
    low, high = HEAT_RADIUS_LIMITS
    heat_radius = min(max(max(p.total_miles for p in paths) * HEAT_RADIUS_SHARE, low), high)
    heat_points = _heat_points(paths, heat_radius)

    # 2. One forecast request for all of them, on a shared grid.
    needed = [(p.lat, p.lon) for points in route_points for p in points] + heat_points
    grid = weather.pick_grid_size(needed, settings.MAX_WEATHER_CELLS)
    start = weather.floor_hour(departure)
    last_arrival = departure + timedelta(seconds=max(p.total_seconds for p in paths))
    end = max(last_arrival, departure + timedelta(hours=settings.HEATMAP_HOURS)) + timedelta(hours=1)
    forecasts = weather.fetch_forecasts(
        {weather.grid_cell(lat, lon, grid) for lat, lon in needed}, start, end
    )

    # 3. Risk at each checkpoint (at the truck's ETA there), then per-route totals.
    routes = []
    summaries = {}
    for route_id, option, points, label_at in zip(ROUTE_IDS, options, route_points, LABEL_FRACTIONS):
        path = option.path
        checkpoints, levels = [], []
        for index, point in enumerate(points):
            eta = departure + timedelta(seconds=point.seconds)
            forecast = forecasts.get(weather.grid_cell(point.lat, point.lon, grid))
            data, level = _checkpoint(index, point, eta, forecast, load_lb)
            checkpoints.append(data)
            levels.append(level)

        segments = build_segments([p.mile for p in points], levels)
        summary = summarize(segments, path.total_seconds)
        summaries[route_id] = summary
        min_step = max(path.total_miles / 3000, 0.02)
        label_point = path.at_mile(path.total_miles * label_at)
        routes.append(
            {
                "id": route_id,
                "name": option.name,
                "distance_miles": round(path.total_miles, 1),
                "duration_seconds": round(path.total_seconds),
                "arrival_time": _iso(departure + timedelta(seconds=path.total_seconds)),
                "label_position": {"lat": round(label_point.lat, 5), "lon": round(label_point.lon, 5)},
                "summary": {
                    "no_travel_miles": round(summary.no_travel_miles, 1),
                    "severe_miles": round(summary.severe_miles, 1),
                    "high_miles": round(summary.high_miles, 1),
                    "moderate_miles": round(summary.miles_by_level[RiskLevel.MODERATE], 1),
                    "low_miles": round(summary.miles_by_level[RiskLevel.LOW], 1),
                    "unknown_miles": round(summary.unknown_miles, 1),
                    "average_risk": round(summary.average_risk, 2),
                    "max_level": None if summary.max_level is None else int(summary.max_level),
                },
                "checkpoints": checkpoints,
                "segments": [
                    {
                        "from_mile": round(s.from_mile, 1),
                        "to_mile": round(s.to_mile, 1),
                        "level": None if s.level is None else int(s.level),
                        "coordinates": path.slice_coords(s.from_mile, s.to_mile, min_step),
                    }
                    for s in segments
                ],
            }
        )

    # 4. Recommendation.
    order = rank(summaries)
    for route in routes:
        route["rank"] = order.index(route["id"]) + 1
        route["recommended"] = route["id"] == order[0]

    # 5. Heatmap: risk intensity at each heat point for every hour of the slider.
    hours = settings.HEATMAP_HOURS
    heatmap_points = []
    for lat, lon in heat_points:
        forecast = forecasts.get(weather.grid_cell(lat, lon, grid))
        values = []
        for hour in range(hours + 1):
            conditions = forecast.at(start + timedelta(hours=hour)) if forecast else None
            values.append(intensity(conditions, load_lb) if conditions else 0.0)
        heatmap_points.append({"lat": round(lat, 4), "lon": round(lon, 4), "values": values})

    return {
        "origin": origin.as_dict(),
        "destination": destination.as_dict(),
        "departure_time": _iso(departure),
        "load_weight_lb": load_lb,
        "sample_interval_miles": interval_miles,
        "weather_grid_degrees": grid,
        "routes": routes,
        "recommendation": explain(order, summaries),
        "heatmap": {
            "start_time": _iso(start),
            "hours": hours,
            "radius_miles": round(heat_radius, 1),
            "points": heatmap_points,
        },
    }
