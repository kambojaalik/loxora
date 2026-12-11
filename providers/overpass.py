"""Compatibility exports for the canonical Overpass provider module."""

from providers.overpass_provider import (
    CATEGORY_TAGS,
    OVERPASS_URL,
    OverpassProvider,
    build_query,
    discover_overpass,
)

__all__ = [
    "CATEGORY_TAGS", "OVERPASS_URL", "OverpassProvider", "build_query",
    "discover_overpass",
]
