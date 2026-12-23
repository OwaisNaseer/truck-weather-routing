"""Place search with Photon (OpenStreetMap data, built for search-as-you-type)."""

from dataclasses import dataclass
from hashlib import sha1

from django.conf import settings
from django.core.cache import cache

from .errors import PlanningError, UpstreamError
from .http import get_json

CACHE_SECONDS = 24 * 3600
# Photon result types that are areas rather than a single building or street.
AREA_KINDS = {"city", "district", "locality", "county", "state"}


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float
    name: str = ""
    kind: str = ""

    def as_dict(self) -> dict:
        return {"label": self.label, "lat": self.lat, "lon": self.lon}


def _label(props: dict) -> str:
    parts = []
    name = props.get("name")
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    for part in (name, street, props.get("city"), props.get("state"), props.get("country")):
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


def search(query: str, limit: int = 5) -> list[Place]:
    query = " ".join(query.split())
    if len(query) < 2:
        return []
    key = f"geocode:{limit}:{sha1(query.lower().encode()).hexdigest()}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    status, body = get_json(
        f"{settings.PHOTON_BASE_URL}/api/",
        {"q": query, "limit": limit, "lang": "en"},
        service="place search",
        timeout=10,
    )
    if status != 200:
        raise UpstreamError("The place search service rejected the request.")

    places = []
    for feature in body.get("features", []):
        lon, lat = feature["geometry"]["coordinates"][:2]
        props = feature.get("properties", {})
        label = _label(props)
        if label and all(p.label != label for p in places):
            places.append(
                Place(
                    label=label,
                    lat=round(lat, 6),
                    lon=round(lon, 6),
                    name=props.get("name", ""),
                    kind=props.get("type", ""),
                )
            )
    cache.set(key, places, CACHE_SECONDS)
    return places


def resolve(query: str) -> Place:
    """Best match for free text typed by the user.

    "London, UK" should mean the city, not a business with London in its name,
    so a city or region named like the first part of the text wins. Otherwise
    the search engine's own first result is used.
    """
    places = search(query)
    if not places:
        raise PlanningError(f'Could not find a place called "{query}".')
    wanted = query.split(",")[0].strip().lower()
    for place in places:
        if place.kind in AREA_KINDS and place.name.lower() == wanted:
            return place
    return places[0]
