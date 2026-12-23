"""One shared HTTP session with a retry for busy public APIs."""

import logging
import time

import requests
from django.conf import settings

from .errors import UpstreamError

logger = logging.getLogger(__name__)

_session = requests.Session()
RETRY_STATUSES = {429, 502, 503, 504}


def get_json(url: str, params: dict, service: str, timeout: float = 30, retries: int = 1):
    """GET a JSON document. Returns (status_code, parsed_body).

    4xx answers are returned to the caller, which knows what they mean for that
    API. Timeouts, network errors and repeated 429/5xx answers raise UpstreamError.
    """
    headers = {"User-Agent": settings.HTTP_USER_AGENT}
    for attempt in range(retries + 1):
        try:
            response = _session.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            if attempt < retries:
                time.sleep(1.0)
                continue
            logger.warning("%s request failed: %s", service, exc)
            raise UpstreamError(f"The {service} service did not respond. Please try again.") from exc

        if response.status_code in RETRY_STATUSES:
            if attempt < retries:
                time.sleep(1.5)
                continue
            if response.status_code == 429:
                raise UpstreamError(
                    f"The {service} service is rate limiting requests. Please wait a minute and try again."
                )
            raise UpstreamError(f"The {service} service is unavailable right now. Please try again.")

        try:
            return response.status_code, response.json()
        except ValueError as exc:
            raise UpstreamError(f"The {service} service sent an unreadable answer.") from exc
    raise UpstreamError(f"The {service} service did not respond. Please try again.")
