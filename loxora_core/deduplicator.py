"""LOXORA Deduplicator — Remove duplicate businesses.

A record is a duplicate if it matches an earlier kept record on:
  - (provider, provider_id), or
  - normalized phone (7+ digits), or
  - normalized name + address (both non-empty).
"""

import re


def normalize_text(value):
    if not value:
        return ""
    value = str(value).lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_phone(value):
    if not value:
        return ""
    return re.sub(r"\D", "", str(value))


def deduplicate_businesses(businesses):
    """Return the unique subset of `businesses`, preserving order."""
    unique = []
    seen_ids = set()
    seen_phones = set()
    seen_name_addr = set()

    for business in businesses:
        provider = str(business.get("provider", "") or "")
        provider_id = str(business.get("provider_id", "") or "").strip()
        phone = normalize_phone(business.get("phone"))
        name = normalize_text(business.get("name"))
        address = normalize_text(business.get("address"))

        is_duplicate = False
        if provider_id and (provider, provider_id) in seen_ids:
            is_duplicate = True
        elif phone and len(phone) >= 7 and phone in seen_phones:
            is_duplicate = True
        elif name and address and f"{name}|{address}" in seen_name_addr:
            is_duplicate = True

        if is_duplicate:
            continue

        unique.append(business)
        if provider_id:
            seen_ids.add((provider, provider_id))
        if phone and len(phone) >= 7:
            seen_phones.add(phone)
        if name and address:
            seen_name_addr.add(f"{name}|{address}")

    return unique
