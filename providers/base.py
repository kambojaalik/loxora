"""LOXORA Provider Base Interface.

All providers must implement `name`, `discover()`, `attribution`,
`license`, `rate_limits`, and `terms`. A new provider must subclass BaseProvider.
"""

from abc import ABC, abstractmethod


class BaseProvider(ABC):
    """Base class for LOXORA data providers."""

    @property
    @abstractmethod
    def name(self):
        """Unique provider name (e.g., 'overpass')."""

    @property
    @abstractmethod
    def attribution(self):
        """Attribution string required for license compliance."""

    @property
    @abstractmethod
    def license(self):
        """License identifier (e.g., 'ODbL 1.0')."""

    @property
    @abstractmethod
    def rate_limit(self):
        """Rate limit description or None."""

    @property
    @abstractmethod
    def terms_url(self):
        """URL to terms of service (or None)."""

    @abstractmethod
    def discover(self, city, category):
        """Discover businesses for a city/category.

        Returns a list of business record dicts with at least:
        name, category, address, phone, website, latitude, longitude,
        provider, provider_id (optional), rating (only if legitimately supplied), review_count (only if supplied).
        """
        pass


class ProviderInfo:
    """Registry metadata for providers."""

    def __init__(self, name, provider_cls):
        self.name = name
        self.provider_cls = provider_cls


def get_available_providers():
    """Return a dict of {name: provider_instance} for enabled providers."""
    import importlib

    providers = {}
    for name in ("overpass", "csv"):
        try:
            module = importlib.import_module(f"providers.{name}")
            instance = getattr(module, "discover_overpass") if name == "overpass" else getattr(module, "discover_csv")
            providers[name] = instance
        except Exception:
            continue
    return providers
