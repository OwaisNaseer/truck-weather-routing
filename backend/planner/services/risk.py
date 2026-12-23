"""Weather risk rules from the assignment brief.

Thresholds per checkpoint:

    Condition   Low          Moderate     High         Severe       No Travel
    Wind        < 25 mph     25-34        35-44        45-54        >= 55
    Rain        < 0.10 in/h  0.10-0.25    0.25-0.50    0.50-1.00    > 1.00
    Snow        < 0.5 in/h   0.5-1.0      1.0-2.0      2.0-3.0      > 3.0

Load rules:

    >= 55 mph                -> No Travel for any load
    45-54 mph and > 30,000 lb -> No Travel
    35-44 mph and > 40,000 lb -> Severe

The table's bands share their edge values (0.25 is listed in two bands), so a
value on an edge is placed in the higher band, except where the table says
"greater than" for No Travel. The checkpoint's risk is the worst of the three
conditions after the load rules are applied.
"""

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: Optional[float]
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Band:
    """Lower edges of Moderate, High, Severe and No Travel for one condition."""

    moderate: float
    high: float
    severe: float
    no_travel: float
    no_travel_inclusive: bool

    def classify(self, value: float) -> RiskLevel:
        if value > self.no_travel or (self.no_travel_inclusive and value == self.no_travel):
            return RiskLevel.NO_TRAVEL
        if value >= self.severe:
            return RiskLevel.SEVERE
        if value >= self.high:
            return RiskLevel.HIGH
        if value >= self.moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW

    def intensity(self, value: float) -> float:
        """Continuous 0-1 score, linear between band edges (0.25 per band)."""
        edges = (0.0, self.moderate, self.high, self.severe, self.no_travel)
        if value >= self.no_travel:
            return 1.0
        for i in range(4):
            if value < edges[i + 1]:
                return 0.25 * (i + (max(value, 0.0) - edges[i]) / (edges[i + 1] - edges[i]))
        return 1.0


WIND = Band(25, 35, 45, 55, no_travel_inclusive=True)
RAIN = Band(0.10, 0.25, 0.50, 1.00, no_travel_inclusive=False)
SNOW = Band(0.5, 1.0, 2.0, 3.0, no_travel_inclusive=False)

HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # with 45-54 mph wind
HEAVY_LOAD_SEVERE_LB = 40_000  # with 35-44 mph wind


@dataclass(frozen=True)
class Assessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_rule_applied: bool
    reasons: list[str] = field(default_factory=list)


def wind_level_for_load(wind_mph: float, load_lb: float) -> tuple[RiskLevel, bool]:
    """Wind risk after the load rules. Returns (level, whether a load rule raised it)."""
    base = WIND.classify(wind_mph)
    if base == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return RiskLevel.NO_TRAVEL, True
    if base == RiskLevel.HIGH and load_lb > HEAVY_LOAD_SEVERE_LB:
        return RiskLevel.SEVERE, True
    return base, False


def assess(weather: Weather, load_lb: float) -> Assessment:
    wind, load_rule_applied = wind_level_for_load(weather.wind_mph, load_lb)
    rain = RAIN.classify(weather.rain_in_hr)
    snow = SNOW.classify(weather.snow_in_hr)
    level = max(wind, rain, snow)

    reasons = []
    if wind > RiskLevel.LOW:
        text = f"Wind {weather.wind_mph:.0f} mph"
        if load_rule_applied:
            text += f" with a {load_lb:,.0f} lb load"
        reasons.append(text)
    if rain > RiskLevel.LOW:
        reasons.append(f"Rain {weather.rain_in_hr:.2f} in/hr")
    if snow > RiskLevel.LOW:
        reasons.append(f"Snow {weather.snow_in_hr:.1f} in/hr")
    return Assessment(level, wind, rain, snow, load_rule_applied, reasons)


def intensity(weather: Weather, load_lb: float) -> float:
    """0-1 score for the heatmap. 0.25 = Moderate edge, 0.5 = High, 0.75 = Severe, 1 = No Travel.

    It is continuous inside a band so calm and breezy hours still look different,
    and it never drops below the band given by the load rules.
    """
    wind_level, _ = wind_level_for_load(weather.wind_mph, load_lb)
    return round(
        max(
            WIND.intensity(weather.wind_mph),
            RAIN.intensity(weather.rain_in_hr),
            SNOW.intensity(weather.snow_in_hr),
            wind_level / 4,
        ),
        3,
    )
