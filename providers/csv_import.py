"""Import CSV records the user owns or is authorized to use."""

import csv
from pathlib import Path

from providers.base import BaseProvider, ProviderError


class CSVProvider(BaseProvider):
    name = "csv_import"
    attribution = "User-determined"
    license = "User-owned data (terms vary by source)"
    rate_limit = "None; reads a local file"
    terms_url = ""

    COLUMN_MAP = {
        "name": ("name", "business_name", "business", "title"),
        "category": ("category", "business category", "type"),
        "address": ("address", "complete_address", "location"),
        "phone": ("phone", "contact_number", "telephone", "mobile"),
        "website": ("website", "url", "site"),
        "latitude": ("latitude", "lat"),
        "longitude": ("longitude", "lng", "lon"),
    }

    @staticmethod
    def _value(row, candidates):
        lookup = {str(key).strip().casefold(): value for key, value in row.items()
                  if key is not None}
        for candidate in candidates:
            value = lookup.get(candidate.casefold())
            if value is not None and str(value).strip():
                return str(value).strip()
        return ""

    def discover(self, city, category, *, csv_path=None):
        if not csv_path:
            raise ProviderError("CSV import requires --csv FILE.")
        path = Path(csv_path).expanduser()
        if not path.is_file():
            raise ProviderError(f"CSV file not found: {path}")

        businesses = []
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as source:
                reader = csv.DictReader(source)
                if not reader.fieldnames:
                    raise ProviderError("CSV is empty or has no header row.")
                name_headers = {h.strip().casefold() for h in reader.fieldnames if h}
                if not name_headers.intersection(self.COLUMN_MAP["name"]):
                    raise ProviderError(
                        "CSV needs a name column (name, business_name, business, or title)."
                    )
                for row in reader:
                    name = self._value(row, self.COLUMN_MAP["name"])
                    if not name:
                        continue
                    businesses.append({
                        "name": name,
                        "category": self._value(row, self.COLUMN_MAP["category"]) or category,
                        "address": self._value(row, self.COLUMN_MAP["address"]),
                        "city": city,
                        "phone": self._value(row, self.COLUMN_MAP["phone"]),
                        "website": self._value(row, self.COLUMN_MAP["website"]),
                        "latitude": self._value(row, self.COLUMN_MAP["latitude"]),
                        "longitude": self._value(row, self.COLUMN_MAP["longitude"]),
                        "provider": self.name,
                        "provider_id": "",
                    })
        except (OSError, UnicodeError, csv.Error) as error:
            raise ProviderError(f"Could not read CSV '{path}': {error}") from error
        return businesses


def discover_csv(csv_path, category=None, city=""):
    """Compatibility helper for callers using the original CSV function."""
    return CSVProvider().discover(city, category or "", csv_path=csv_path)
