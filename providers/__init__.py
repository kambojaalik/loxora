"""LOXORA Providers — pluggable business discovery backends."""

from providers.overpass_provider import discover_overpass
from providers.csv_import import discover_csv

PROVIDERS = {
    "overpass": discover_overpass,
    "csv": discover_csv,
}

__all__ = ["PROVIDERS", "discover_overpass", "discover_csv"]