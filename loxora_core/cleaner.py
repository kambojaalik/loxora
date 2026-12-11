"""LOXORA Cleaner — Normalize business records.

Canonical fields: name, category, address, city, phone, website,
latitude, longitude, provider, provider_id, rating, review_count.
Rating/review_count are kept only if a provider legitimately supplied them.
Missing values stay blank — never fabricated.
"""

import csv
import json
import os
from pathlib import Path


def clean_value(value):
    """Strip whitespace; treat null/none/nan/empty as empty string."""
    if value is None:
        return ""
    value = str(value).strip()
    if value.lower() in ("null", "none", "nan", ""):
        return ""
    return value


def clean_business(row, default_city="", default_category=""):
    """Clean and normalize one business record to the canonical schema."""
    name = clean_value(row.get("name") or row.get("title") or row.get("business_name"))
    category = clean_value(row.get("category")) or clean_value(default_category)
    address = clean_value(row.get("address") or row.get("complete_address"))
    city = clean_value(row.get("city")) or clean_value(default_city)
    phone = clean_value(row.get("phone"))
    website = clean_value(row.get("website"))
    latitude = clean_value(row.get("latitude") or row.get("lat"))
    longitude = clean_value(row.get("longitude") or row.get("lng") or row.get("lon"))
    provider = clean_value(row.get("provider"))
    provider_id = clean_value(row.get("provider_id") or row.get("place_id") or row.get("id"))
    rating = clean_value(row.get("rating") or row.get("review_rating") or row.get("google_rating"))
    review_count = clean_value(row.get("review_count") or row.get("reviews") or row.get("google_reviews"))
    return {
        "name": name, "category": category, "address": address, "city": city,
        "phone": phone, "website": website, "latitude": latitude,
        "longitude": longitude, "provider": provider, "provider_id": provider_id,
        "rating": rating, "review_count": review_count,
    }


def clean_csv_file(csv_path, output_path=None):
    """Clean a CSV file into canonical records; optionally write JSON."""
    if not os.path.exists(csv_path):
        print(f"ERROR: CSV file not found: {csv_path}")
        return []
    print(f"Cleaning: {csv_path}")
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        businesses = []
        for row in csv.DictReader(f):
            business = clean_business(row)
            if business["name"]:
                businesses.append(business)
    if output_path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(businesses, f, indent=2, ensure_ascii=False)
    print(f"Businesses processed: {len(businesses)}")
    return businesses
