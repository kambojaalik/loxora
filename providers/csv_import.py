"""CSV import provider for LOXORA.

Imports businesses from a user-supplied CSV file you own or have authorization to use.
Required columns: name, category, address, phone
Optional: website, latitude, longitude

Provider: csv
License: User-owned data (varies)
Attribution: User-determined
"""

import csv


class CSVProvider:
    """CSV file import provider."""

    name = "csv_import"
    attribution = "User-determined"
    license = "User-owned data"
    rate_limit = "None (local file)"
    terms_url = ""

    # Map CSV column names (lowercase, flexible variants) to canonical fields
    COLUMN_MAP = {
        "name": ["name", "business_name", "business", "title", "Name"],
        "category": ["category", "Business Category", "type"],
        "address": ["address", "Address", "complete_address", "location"],
        "phone": ["phone", "Phone", "contact_number", "telephone", "mobile"],
        "website": ["website", "Website", "url", "site"],
        "latitude": ["latitude", "Latitude", "lat"],
        "longitude": ["longitude", "Longitude", "lng", "lon"],
    }

    def _get_first_present(self, row, candidates):
        """Get the first non-empty value from candidates (case-insensitive)."""
        for candidate in candidates:
            # Exact match
            if candidate in row:
                val = row[candidate] or ""
                return str(val).strip()
            # Case-insensitive match
            for key in row:
                if key.lower() == candidate.lower():
                    val = row[key] or ""
                    return str(val).strip()
        return ""

    def discover(self, csv_path, category=None, city=""):
        """Import businesses from a CSV file.

        Args:
            csv_path: Path to the .csv file
            category: Default category if not in CSV
            city: Default city if not in CSV

        Returns:
            List of business record dicts.
        """
        businesses = []

        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)

            for row in reader:
                name = self._get_first_present(row, self.COLUMN_MAP["name"])
                if not name:
                    continue

                biz_category = self._get_first_present(row, self.COLUMN_MAP["category"])
                if not biz_category and category:
                    biz_category = category

                address = self._get_first_present(row, self.COLUMN_MAP["address"])
                phone = self._get_first_present(row, self.COLUMN_MAP["phone"])
                website = self._get_first_present(row, self.COLUMN_MAP["website"])
                lat = self._get_first_present(row, self.COLUMN_MAP["latitude"])
                lng = self._get_first_present(row, self.COLUMN_MAP["longitude"])

                business = {
                    "name": name,
                    "category": biz_category,
                    "address": address,
                    "phone": phone,
                    "website": website,
                    "latitude": lat,
                    "longitude": lng,
                    "provider": self.name,
                    "provider_id": "",  # CSV rows have no stable ID
                }

                businesses.append(business)

        return businesses


def discover_csv(csv_path, category=None, city=""):
    """Convenience function: import businesses from a CSV file.

    Args:
        csv_path: Path to the .csv file
        category: Default category if not in CSV
        city: Default city if not in CSV

    Returns:
        List of business record dicts.
    """
    provider = CSVProvider()
    return provider.discover(csv_path, category, city)
