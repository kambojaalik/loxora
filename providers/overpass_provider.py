"""OpenStreetMap Overpass provider.

Overpass data is from OpenStreetMap contributors and is available under ODbL
1.0. Queries are city/category-scoped, sent one at a time, and use a
descriptive User-Agent. Do not add high-volume or bulk-download behavior.
"""

import os
import re
import threading
import time
from urllib.parse import urlparse

import requests

from providers.base import BaseProvider, ProviderError

DEFAULT_OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_URL = os.environ.get("LOXORA_OVERPASS_URL", DEFAULT_OVERPASS_URL).strip()
USER_AGENT = os.environ.get(
    "LOXORA_USER_AGENT", "LOXORA/1.0 (+https://github.com/kambojaalik/loxora)"
).strip()
REQUEST_TIMEOUT = 45
MIN_REQUEST_INTERVAL = 1.0
_LAST_REQUEST = 0.0
_REQUEST_LOCK = threading.Lock()

CATEGORY_TAGS = {
    "interior designers": (("shop", "interior_decoration"), ("office", "interior_designer")),
    "architects": (("office", "architect"),),
    "builders": (("craft", "builder"), ("office", "construction_company")),
    "real estate": (("office", "estate_agent"),),
    "property dealers": (("office", "estate_agent"),),
    "salons": (("shop", "hairdresser"), ("shop", "beauty"), ("leisure", "beauty_salon")),
    "beauty parlours": (("shop", "beauty"), ("leisure", "beauty_salon")),
    "gyms": (("leisure", "fitness_centre"), ("leisure", "gym")),
    "restaurants": (("amenity", "restaurant"), ("amenity", "fast_food")),
    "cafes": (("amenity", "cafe"),),
    "clothing stores": (("shop", "clothes"), ("shop", "fashion")),
    "jewellery stores": (("shop", "jewelry"), ("shop", "jewellery")),
    "furniture stores": (("shop", "furniture"),),
    "home decor": (("shop", "interior_decoration"), ("shop", "homeware")),
    "dentists": (("amenity", "dentist"), ("healthcare", "dentist")),
    "clinics": (("amenity", "clinic"), ("healthcare", "clinic")),
    "photographers": (("craft", "photographer"), ("office", "photographer")),
    "coaching institutes": (("office", "educational_institution"),),
    "car dealers": (("shop", "car"),),
    "bakeries": (("shop", "bakery"),),
}


def _validate_endpoint(endpoint):
    parsed = urlparse(endpoint)
    if parsed.scheme == "https" and parsed.netloc:
        return endpoint
    if parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
        return endpoint
    raise ProviderError(
        "LOXORA_OVERPASS_URL must use HTTPS; HTTP is allowed only for localhost."
    )


def build_query(city, category):
    """Build one bounded Overpass query for a named administrative area."""
    city_main = str(city or "").split(",", 1)[0].strip()
    if not city_main:
        raise ProviderError("Enter a city or place name.")
    tags = CATEGORY_TAGS.get(str(category or "").strip().casefold())
    if not tags:
        available = ", ".join(sorted(CATEGORY_TAGS))
        raise ProviderError(f"Unsupported Overpass category. Supported: {available}")

    # Escaping both the QL string and regex characters prevents input from
    # changing the query structure while retaining an exact city-name match.
    city_regex = re.escape(city_main).replace('"', r'\"')
    selectors = "\n".join(
        f'nwr["{key}"="{value}"](area.cityArea);'
        for key, value in tags
    )
    return (
        "[out:json][timeout:30];\n"
        f'area["name"~"^{city_regex}$",i]["boundary"="administrative"]->.cityArea;\n'
        "(\n" + selectors + "\n);\n"
        "out center tags;"
    )


def _wait_for_rate_limit():
    global _LAST_REQUEST
    with _REQUEST_LOCK:
        wait = MIN_REQUEST_INTERVAL - (time.monotonic() - _LAST_REQUEST)
        if wait > 0:
            time.sleep(wait)
        _LAST_REQUEST = time.monotonic()


class OverpassProvider(BaseProvider):
    name = "overpass"
    attribution = "© OpenStreetMap contributors"
    license = "ODbL 1.0"
    rate_limit = "One query per second per LOXORA process; public service limits apply"
    terms_url = "https://www.openstreetmap.org/about/terms"

    def __init__(self, endpoint=None, session=None):
        self.endpoint = _validate_endpoint(endpoint or OVERPASS_URL)
        self.session = session or requests

    def discover(self, city, category):
        query = build_query(city, category)
        _wait_for_rate_limit()
        try:
            response = self.session.post(
                self.endpoint,
                data={"data": query},
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.RequestException as error:
            raise ProviderError(
                f"Could not reach Overpass ({error}). Check your connection and try later."
            ) from error

        if response.status_code in (429, 502, 503, 504):
            raise ProviderError(
                f"Overpass returned HTTP {response.status_code}; the public service may be busy or rate-limiting requests. Wait before retrying."
            )
        if response.status_code != 200:
            raise ProviderError(
                f"Overpass returned HTTP {response.status_code}. Verify the city/category or try again later."
            )
        try:
            payload = response.json()
        except (ValueError, requests.JSONDecodeError) as error:
            raise ProviderError("Overpass returned an invalid JSON response.") from error
        elements = payload.get("elements") if isinstance(payload, dict) else None
        if not isinstance(elements, list):
            raise ProviderError("Overpass response did not contain an elements list.")

        businesses = []
        for element in elements:
            tags = element.get("tags", {}) or {}
            name = str(tags.get("name", "")).strip()
            if not name:
                continue
            osm_category = next(
                (tags.get(key) for key in ("shop", "amenity", "office", "craft", "leisure", "healthcare") if tags.get(key)),
                category,
            )
            address_parts = [
                tags.get("addr:housenumber", ""), tags.get("addr:street", ""),
                tags.get("addr:city", ""), tags.get("addr:state", ""),
                tags.get("addr:postcode", ""),
            ]
            address = ", ".join(str(part).strip() for part in address_parts if part and str(part).strip())
            center = element.get("center") or {}
            lat = element.get("lat", center.get("lat", ""))
            lon = element.get("lon", center.get("lon", ""))
            businesses.append({
                "name": name,
                "category": osm_category,
                "address": address,
                "city": city,
                "phone": tags.get("contact:phone") or tags.get("phone") or "",
                "website": tags.get("contact:website") or tags.get("website") or "",
                "latitude": str(lat) if lat is not None else "",
                "longitude": str(lon) if lon is not None else "",
                "provider": self.name,
                "provider_id": f"{element.get('type', '')}/{element.get('id', '')}",
                "rating": "",
                "review_count": "",
            })
        return businesses


def discover_overpass(category, city):
    """Compatibility helper for the original convenience function."""
    return OverpassProvider().discover(city, category)
