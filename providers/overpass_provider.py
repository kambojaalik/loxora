"""OpenStreetMap Overpass provider for LOXORA.

Queries the public Overpass API for businesses in a city, then keeps the
ones whose tags match the requested category. Licensed under the Open
Database License (ODbL) 1.0 - preserve attribution: (c) OpenStreetMap contributors.
Rate limit: 1 request per second per IP. Terms: https://www.openstreetmap.org/about/terms
"""

import re
import time

import requests

_LAST_REQUEST = 0.0
_MIN_INTERVAL = 1.0
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Friendly category -> OSM tag values that indicate the category.
CATEGORY_TAGS = {
    "interior designers": ("shop=interior_decoration", "office=interior_designer"),
    "architects": ("office=architect",),
    "builders": ("craft=builder", "office=construction_company"),
    "real estate": ("office=estate_agent",),
    "property dealers": ("office=estate_agent",),
    "salons": ("shop=hairdresser", "shop=beauty", "leisure=beauty_salon"),
    "beauty parlours": ("shop=beauty", "leisure=beauty_salon"),
    "gyms": ("leisure=fitness_centre", "leisure=gym"),
    "restaurants": ("amenity=restaurant", "amenity=fast_food"),
    "cafes": ("amenity=cafe",),
    "clothing stores": ("shop=clothes", "shop=fashion"),
    "jewellery stores": ("shop=jewelry", "shop=jewellery"),
    "furniture stores": ("shop=furniture",),
    "home decor": ("shop=interior_decoration", "shop=homeware"),
    "dentists": ("amenity=dentist", "healthcare=dentist"),
    "clinics": ("amenity=clinic", "healthcare=clinic"),
    "photographers": ("craft=photographer", "office=photographer"),
    "coaching institutes": ("amenity=college", "office=educational_institution"),
    "car dealers": ("shop=car", "shop=car_repair"),
    "bakeries": ("shop=bakery",),
}


def _escape(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def build_query(city, category):
    """Build an Overpass QL query for a city/category pair."""
    city_main = str(city).split(",")[0].strip()
    tags = CATEGORY_TAGS.get(str(category).strip().lower())
    parts = []
    if tags:
        for tag in tags:
            key, _, val = tag.partition("=")
            parts.append(f'node["{key}"="{val}"]["addr:city"~"{_escape(city_main)}",i];')
            parts.append(f'way["{key}"="{val}"]["addr:city"~"{_escape(city_main)}",i];')
    else:
        # Generic fallback: any named place tagged with an address in the city.
        parts.append(f'node["name"]["addr:city"~"{_escape(city_main)}",i];')
        parts.append(f'way["name"]["addr:city"~"{_escape(city_main)}",i];')
    union = "\n".join(parts)
    return f"[out:json][timeout:60];\n(\n{union}\n);\nout center;"


class OverpassProvider:
    name = "overpass"
    attribution = "(c) OpenStreetMap contributors"
    license = "ODbL 1.0"
    rate_limit = "1 request per second per IP"
    terms_url = "https://www.openstreetmap.org/about/terms"

    def discover(self, category, city):
        global _LAST_REQUEST
        now = time.time()
        elapsed = now - _LAST_REQUEST
        if elapsed < _MIN_INTERVAL:
            time.sleep(_MIN_INTERVAL - elapsed)
        _LAST_REQUEST = time.time()

        query = build_query(city, category)
        try:
            response = requests.get(OVERPASS_URL, params={"data": query}, timeout=30)
        except Exception as error:
            print(f"Overpass query failed: {error}")
            return []
        if response.status_code != 200:
            print(f"Overpass API error: HTTP {response.status_code}")
            return []
        try:
            data = response.json()
        except Exception as error:
            print(f"Overpass response was not JSON: {error}")
            return []

        businesses = []
        for element in data.get("elements", []):
            tags = element.get("tags", {}) or {}
            name = (tags.get("name") or "").strip()
            if not name:
                continue
            cat = (tags.get("shop") or tags.get("amenity") or tags.get("office")
                   or tags.get("craft") or tags.get("leisure") or category)
            addr_parts = [
                tags.get("addr:housenumber", ""), tags.get("addr:street", ""),
                tags.get("addr:city", ""), tags.get("addr:state", ""),
                tags.get("addr:postcode", ""),
            ]
            address = ", ".join(p.strip() for p in addr_parts if p and p.strip())
            if not address:
                address = str(city)
            lat = element.get("lat") or (element.get("center") or {}).get("lat", "")
            lng = element.get("lon") or (element.get("center") or {}).get("lon", "")
            businesses.append({
                "name": name,
                "category": cat,
                "address": address,
                "city": str(city),
                "phone": tags.get("contact:phone", "") or tags.get("phone", "") or "",
                "website": tags.get("website", "") or tags.get("contact:website", "") or "",
                "latitude": str(lat) if lat != "" else "",
                "longitude": str(lng) if lng != "" else "",
                "provider": self.name,
                "provider_id": f"{element.get('type','')}/{element.get('id','')}",
                # Rating/review count are not supplied by OSM - left blank, never invented.
                "rating": "",
                "review_count": "",
            })
        return businesses


def discover_overpass(category, city):
    """Discover businesses via OpenStreetMap Overpass. Returns record dicts."""
    return OverpassProvider().discover(category, city)
