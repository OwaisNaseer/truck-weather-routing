"""Route scoring and the recommendation.

A route is cut into segments between neighbouring checkpoints. A segment takes
the worse risk of its two ends, so bad weather at a checkpoint counts for the
road on both sides of it.

Routes are compared in the order given in the brief:

    1. fewest Severe miles
    2. fewest High miles
    3. lowest average risk
    4. shortest travel time

No Travel is worse than Severe, so No Travel miles are compared before step 1.
"""

from dataclasses import dataclass
from typing import Optional, Sequence

from .risk import RiskLevel


@dataclass(frozen=True)
class Segment:
    from_mile: float
    to_mile: float
    level: Optional[RiskLevel]  # None when the forecast does not reach that far

    @property
    def miles(self) -> float:
        return self.to_mile - self.from_mile


@dataclass(frozen=True)
class RouteSummary:
    total_miles: float
    duration_seconds: float
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float
    average_risk: float
    max_level: Optional[RiskLevel]

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]

    @property
    def sort_key(self) -> tuple:
        return (
            round(self.no_travel_miles, 1),
            round(self.severe_miles, 1),
            round(self.high_miles, 1),
            round(self.average_risk, 2),
            round(self.duration_seconds),
        )


def build_segments(miles: Sequence[float], levels: Sequence[Optional[RiskLevel]]) -> list[Segment]:
    segments = []
    for i in range(len(miles) - 1):
        a, b = levels[i], levels[i + 1]
        level = None if a is None or b is None else max(a, b)
        segments.append(Segment(miles[i], miles[i + 1], level))
    return segments


def summarize(segments: Sequence[Segment], duration_seconds: float) -> RouteSummary:
    miles_by_level = {level: 0.0 for level in RiskLevel}
    unknown = 0.0
    for segment in segments:
        if segment.level is None:
            unknown += segment.miles
        else:
            miles_by_level[segment.level] += segment.miles

    known = sum(miles_by_level.values())
    weighted = sum(level * miles for level, miles in miles_by_level.items())
    known_levels = [s.level for s in segments if s.level is not None]
    return RouteSummary(
        total_miles=known + unknown,
        duration_seconds=duration_seconds,
        miles_by_level=miles_by_level,
        unknown_miles=unknown,
        average_risk=weighted / known if known else 0.0,
        max_level=max(known_levels) if known_levels else None,
    )


def rank(summaries: dict[str, RouteSummary]) -> list[str]:
    """Route ids from best to worst."""
    return sorted(summaries, key=lambda route_id: summaries[route_id].sort_key)


def _minutes(seconds: float) -> str:
    minutes = round(abs(seconds) / 60)
    hours, rest = divmod(minutes, 60)
    if hours and rest:
        return f"{hours} h {rest} min"
    return f"{hours} h" if hours else f"{rest} min"


def _difference(best: RouteSummary, other: RouteSummary, other_id: str) -> str:
    """The first rule, in priority order, where `best` beats `other`."""
    checks = (
        ("No Travel", best.no_travel_miles, other.no_travel_miles),
        ("Severe", best.severe_miles, other.severe_miles),
        ("High", best.high_miles, other.high_miles),
    )
    for label, mine, theirs in checks:
        if round(mine, 1) != round(theirs, 1):
            return f"{mine:.0f} {label} miles against {theirs:.0f} on Route {other_id}"
    if round(best.average_risk, 2) != round(other.average_risk, 2):
        return (
            f"lower average risk than Route {other_id} "
            f"({best.average_risk:.2f} against {other.average_risk:.2f})"
        )
    if round(best.duration_seconds) != round(other.duration_seconds):
        saved = other.duration_seconds - best.duration_seconds
        return f"same weather risk as Route {other_id} and {_minutes(saved)} faster"
    return f"equal to Route {other_id} on risk and time"


def explain(order: list[str], summaries: dict[str, RouteSummary]) -> dict:
    best_id = order[0]
    best = summaries[best_id]
    reasons = [_difference(best, summaries[other], other) for other in order[1:]]

    fastest_id = min(summaries, key=lambda r: summaries[r].duration_seconds)
    if fastest_id != best_id:
        extra = best.duration_seconds - summaries[fastest_id].duration_seconds
        reasons.append(f"{_minutes(extra)} longer than the fastest option (Route {fastest_id})")

    advisory = None
    if best.no_travel_miles > 0:
        advisory = (
            "Every route crosses No Travel conditions at this departure time. "
            "Delay the trip or change the departure time."
        )
    elif best.unknown_miles > 0:
        advisory = (
            "Part of this trip is beyond the forecast range, so those miles are not scored."
        )
    return {"route_id": best_id, "reasons": reasons, "advisory": advisory}
