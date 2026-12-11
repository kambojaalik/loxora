"""Shared interface and registry for LOXORA discovery providers."""

from abc import ABC, abstractmethod


class ProviderError(RuntimeError):
    """A discovery provider could not complete a request safely."""


class BaseProvider(ABC):
    """Metadata and discovery contract implemented by each provider."""

    name = ""
    attribution = ""
    license = ""
    rate_limit = None
    terms_url = ""

    @abstractmethod
    def discover(self, city, category, **options):
        """Return source records for a city/category pair."""


def get_available_providers():
    """Return the explicitly supported provider instances."""
    from providers.csv_import import CSVProvider
    from providers.overpass_provider import OverpassProvider

    return {
        "csv": CSVProvider(),
        "overpass": OverpassProvider(),
    }
