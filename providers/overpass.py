"""OpenStreetMap Overpass provider for LOXORA.

Uses the public Overpass Turbo API to discover businesses by city and category.
Licensed under Open Database License (ODbL) 1.0 — preserve attribution.

Provider: overpass
License: ODbL 1.0
Attribution: © OpenStreetMap contributors
Rate limit: 1 request per second per IP
Terms: https://www.openstreetmap.org/about/terms
"""

import json
import time
import requests

# Rate limiting
_LAST_REQUEST = 0
_MIN_INTERVAL = 1.0  # 1 second between requests


class OverpassProvider:
    """OpenStreetMap Overpass discovery provider."""

    name = "overpass"
    attribution = "© OpenStreetMap contributors"
    license = "ODbL 1.0"
    rate_limit = "1 request per second per IP"
    terms_url = "https://www.openstreetmap.org/about/terms"

    # Overpass QL query templates
    QUERY_TEMPLATES = {
        "interior designers": (
            '[out:json][timeout:60]'
            '("interior designer"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "architects": (
            '[out:json][timeout:60]'
            '("architecture"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "builders": (
            '[out:json][timeout:60]'
            '("construction"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "real estate": (
            '[out:json][timeout:60]'
            '("real_estate_agent"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "property dealers": (
            '[out:json][timeout:60]'
            '("estate_agent"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "salons": (
            '[out:json][timeout:60]'
            '("salon"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "beauty parlours": (
            '[out:json][timeout:60]'
            '("beauty_parlour"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "gyms": (
            '[out:json][timeout:60]'
            '("gym"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "restaurants": (
            '[out:json][timeout:60]'
            '("restaurant"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "cafes": (
            '[out:json][timeout:60]'
            '("cafe"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "clothing stores": (
            '[out:json][timeout:60]'
            '("clothes"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "jewellery stores": (
            '[out:json][timeout:60]'
            '("jewellery"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "furniture stores": (
            '[out:json][timeout:60]'
            '("furniture"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "home decor": (
            '[out:json][timeout:60]'
            '("home_decoration"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "dentists": (
            '[out:json][timeout:60]'
            '("doctor"["addr:street"]({{city}}'
            '["specialty"="dentist"])({{bbox}}); out center;'
        ),
        "clinics": (
            '[out:json][timeout:60]'
            '("clinic"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "photographers": (
            '[out:json][timeout:60]'
            '("photographer"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "coaching institutes": (
            '[out:json][timeout:60]'
            '("coaching"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "car dealers": (
            '[out:json][timeout:60]'
            '("car_dealer"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
        "bakeries": (
            '[out:json][timeout:60]'
            '("bakery"["addr:street"]({{city}})'
            '({{bbox}}); out center;'
        ),
    }

    def discover(self, category, city):
        """Discover businesses for a city/category pair.

        Returns a list of business record dicts.
        """
        # Rate limit
        global _LAST_REQUEST
        now = time.time()
        elapsed = now - _LAST_REQUEST
        if elapsed < _MIN_INTERVAL:
            time.sleep(_MIN_INTERVAL - elapsed)
        _LAST_REQUEST = time.time()

        # Normalize category to template key
        template_key = category.lower().replace(" ", "_").replace("-", "_")
        if template_key not in self.QUERY_TEMPLATES:
            # Fall back to generic search
            template_key = "general"

        query_template = self.QUERY_TEMPLATES.get(
            template_key,
            '[out:json][timeout:60]; node["addr:street"]({{city}}); way["addr:street"]({{city}}); relation["addr:street"]({{city}}); out center;'
        )

        # Format city for query
        city_encoded = city.replace(" ", "%20")

        # Build Overpass QL query
        # We'll use a simpler approach: Overpass API with place name
        overpass_url = "http://overpass-api.de/api/interpreter"

        # Construct query that searches by place name
        query = f"""
        [out:json][timeout:180];
        (
          node["name"]({{city}});
          way["name"]({{city}});
          relation["name"]({{city}});
        );
        out center;
        """

        try:
            response = requests.get(overpass_url, params={"data": query}, timeout=30)
            if response.status_code != 200:
                print(f"Overpass API error: HTTP {response.status_code}")
                return []

            data = response.json()
            businesses = []

            for element in data.get("elements", []):
                if element.get("type") not in ("node", "way", "relation"):
                    continue

                # Get tags
                tags = element.get("tags", {})

                name = tags.get("name", "")
                if not name:
                    # Try ref or other common fields
                    name = tags.get("ref", "")

                if not name:
                    continue

                # Determine category from tags or default
                cat = tags.get("shop") or tags.get("amenity") or tags.get("building") or category

                # Get address
                address = tags.get("addr:street", "")
                if not address:
                    address = tags.get("addr:housename", "")
                if not address:
                    address = tags.get("addr:postcode", "")
                if not address:
                    address = tags.get("addr:city", "")
                if not address:
                    address = tags.get("addr:state", "")
                full_address = ", ". filter(None, [address, city]) if address else city

                # Get coordinates
                lat = element.get("lat") or element.get("center", {}).get("lat", "")
                lng = element.get("lon") or element.get("center", {}).get("lon", "")

                # Get website if present
                website = tags.get("website", "")
                if not website and tags.get("addr:street"):
                    # Construct a plausible website from address (best effort only)
                    website = ""

                # Phone (rare in OSM, but some have contact:phone)
                phone = tags.get("contact:phone", "")

                # Rating and review count are NOT typically in OSM — leave blank
                # rather than fabricating. This is by design per LOXORA rules.

                business = {
                    "name": name,
                    "category": cat or category,
                    "address": full_address,
                    "phone": phone if phone else "",
                    "website": website,
                    "latitude": str(lat) if lat else "",
                    "longitude": str(lng) if lng else "",
                    "provider": self.name,
                    "provider_id": element.get("id", ""),
                }

                businesses.append(business)

            return businesses

        except Exception as e:
            print(f"Overpass query failed: {e}")
            return []


def discover_overpass(category, city):
    """Convenience function: discover businesses using Overpass.

    Args:
        category: Business category string (e.g., 'Interior Designers')
        city: City and state string (e.g., 'Fazilka, Punjab')

    Returns:
        List of business record dicts.
    """
    provider = OverpassProvider()
    results = provider.discover(category, city)
    return results
