class PlanningError(Exception):
    """The request is valid JSON but cannot be planned (unknown place, no road route)."""


class UpstreamError(Exception):
    """A third-party API (routing, geocoding or weather) failed or timed out."""
