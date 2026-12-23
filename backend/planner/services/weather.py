"""Hourly forecasts from Open-Meteo.

Points are snapped to a lat/lon grid before the request. Checkpoints that fall in
the same grid cell share one forecast, which keeps a long trip (hundreds of
checkpoints on three routes) inside the free API limits. The grid starts at 0.1
degrees (about 7 miles) and only gets coarser when a plan needs too many cells.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from django.conf import settings
from django.core.cache import cache

from .errors import UpstreamError
from .http import get_json
from .risk import Weather

GRID_SIZES = (0.1, 0.2, 0.4, 0.8)
BATCH_SIZE = 100
CACHE_SECONDS = 30 * 60
HOUR_FORMAT = "%Y-%m-%dT%H:00"

Cell = tuple[float, float]


def floor_hour(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


@dataclass(frozen=True)
class HourlyForecast:
    """Forecast for one grid cell. Index 0 is the hour `start` (UTC)."""

    start: datetime
    wind_mph: list[Optional[float]]
    gust_mph: list[Optional[float]]
    rain_in: list[Optional[float]]
    snow_in: list[Optional[float]]

    def at(self, moment: datetime) -> Optional[Weather]:
        """Weather for the forecast hour nearest to `moment`, or None if not covered."""
        index = round((moment - self.start).total_seconds() / 3600)
        if index < 0 or index >= len(self.wind_mph) or self.wind_mph[index] is None:
            return None
        return Weather(
            wind_mph=self.wind_mph[index],
            gust_mph=self.gust_mph[index],
            rain_in_hr=self.rain_in[index] or 0.0,
            snow_in_hr=self.snow_in[index] or 0.0,
        )


def grid_cell(lat: float, lon: float, size: float) -> Cell:
    return (round(round(lat / size) * size, 4), round(round(lon / size) * size, 4))


def pick_grid_size(points: Iterable[tuple[float, float]], max_cells: int) -> float:
    """Finest grid that keeps the number of distinct cells within `max_cells`."""
    points = list(points)
    for size in GRID_SIZES:
        if len({grid_cell(lat, lon, size) for lat, lon in points}) <= max_cells:
            return size
    return GRID_SIZES[-1]


def _fetch_batch(cells: list[Cell], start: datetime, end: datetime) -> dict[Cell, HourlyForecast]:
    status, body = get_json(
        f"{settings.OPEN_METEO_BASE_URL}/v1/forecast",
        {
            "latitude": ",".join(str(lat) for lat, _ in cells),
            "longitude": ",".join(str(lon) for _, lon in cells),
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "start_hour": start.strftime(HOUR_FORMAT),
            "end_hour": end.strftime(HOUR_FORMAT),
        },
        service="weather",
        timeout=30,
    )
    if status != 200:
        reason = body.get("reason", "") if isinstance(body, dict) else ""
        raise UpstreamError(f"The weather service rejected the request. {reason}".strip())

    locations = body if isinstance(body, list) else [body]
    forecasts = {}
    for cell, location in zip(cells, locations):
        hourly = location["hourly"]
        # Open-Meteo reports steady rain and convective showers separately.
        rain = [
            None if r is None and s is None else (r or 0.0) + (s or 0.0)
            for r, s in zip(hourly["rain"], hourly["showers"])
        ]
        forecasts[cell] = HourlyForecast(
            start=start,
            wind_mph=hourly["wind_speed_10m"],
            gust_mph=hourly["wind_gusts_10m"],
            rain_in=rain,
            snow_in=hourly["snowfall"],
        )
    return forecasts


def fetch_forecasts(cells: Iterable[Cell], start: datetime, end: datetime) -> dict[Cell, HourlyForecast]:
    """Hourly forecasts for each cell from `start` to `end` (both inclusive)."""
    start, end = floor_hour(start), floor_hour(end)
    horizon = floor_hour(datetime.now(timezone.utc)) + timedelta(days=settings.FORECAST_HORIZON_DAYS)
    end = max(start, min(end, horizon))

    def key(cell: Cell) -> str:
        return f"wx:{cell[0]}:{cell[1]}:{start:%Y%m%d%H}:{end:%Y%m%d%H}"

    cells = sorted(set(cells))
    result = {}
    missing = []
    for cell in cells:
        cached = cache.get(key(cell))
        if cached is None:
            missing.append(cell)
        else:
            result[cell] = cached

    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
            for forecasts in pool.map(lambda batch: _fetch_batch(batch, start, end), batches):
                for cell, forecast in forecasts.items():
                    cache.set(key(cell), forecast, CACHE_SECONDS)
                    result[cell] = forecast
    return result
