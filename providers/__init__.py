"""LOXORA discovery providers and provider metadata."""

from providers.base import ProviderError, get_available_providers
from providers.csv_import import CSVProvider, discover_csv
from providers.overpass_provider import OverpassProvider, discover_overpass

PROVIDERS = {"csv": CSVProvider, "overpass": OverpassProvider}

__all__ = [
    "CSVProvider", "OverpassProvider", "ProviderError", "PROVIDERS",
    "discover_csv", "discover_overpass", "get_available_providers",
]
