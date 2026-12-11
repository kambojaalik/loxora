"""LOXORA Google Sheets sync to the user's own spreadsheet.

Tabs: CONTROL (run metadata) and ALL BUSINESSES (records).
Each user configures their own spreadsheet ID and service-account
credentials locally — see README. No credentials ship with LOXORA.
"""

import json
import os
from datetime import datetime
from pathlib import Path

try:
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False

PLACEHOLDER_ID = "YOUR_SPREADSHEET_ID_HERE"
DEFAULT_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

COLUMNS = [
    "Run ID", "Business", "Category", "Address", "City", "Phone", "Website",
    "Latitude", "Longitude", "Provider", "Provider ID", "Rating",
    "Review Count", "Last Updated",
]


def _load_config(root):
    cfg_path = Path(root) / "config" / "google_sheets_config.json"
    if not cfg_path.exists():
        print("Google Sheets not configured: config/google_sheets_config.json not found.")
        print("See README setup. Copy config/google_sheets_config.example.json and add your own spreadsheet ID.")
        return None
    try:
        config = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("configuration must be a JSON object")
        return config
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        print(f"ERROR reading Sheets config: {error}")
        return None


def _credentials_path(root, config):
    env_path = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip()
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else Path(root) / p
    rel = (config or {}).get("credentials_file", "config/google_service_account.json")
    p = Path(rel)
    return p if p.is_absolute() else Path(root) / p


def _load_credentials(root, config):
    if not GOOGLE_AVAILABLE:
        return None
    creds_path = _credentials_path(root, config)
    if not creds_path.exists():
        print(f"Warning: credentials file not found: {creds_path}")
        print("Sync will run in simulation mode (no API calls).")
        return None
    try:
        # Keep the grant limited to the single scope needed to edit the
        # spreadsheet explicitly shared with this service account.
        return Credentials.from_service_account_file(
            str(creds_path), scopes=DEFAULT_SCOPES
        )
    except Exception as error:
        print(f"Error loading credentials: {error}")
        return None


def _load_manifest(root, run_id):
    path = Path(root) / "data" / "runs" / f"run-{run_id}" / "manifest.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _spreadsheet_id(config):
    env_id = os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip()
    if env_id and env_id != PLACEHOLDER_ID:
        return env_id
    return ((config or {}).get("spreadsheet_id", "") or "").strip()


def test_connection(root):
    """Test Google Sheets connectivity. Returns (ok, message)."""
    if not GOOGLE_AVAILABLE:
        return False, "Google API libraries not installed. Run: pip install -r requirements.txt"
    config = _load_config(root)
    if config is None:
        return False, "Sheets config missing (see README setup)."
    sid = _spreadsheet_id(config)
    if not sid or sid == PLACEHOLDER_ID:
        return False, "Spreadsheet ID not configured (still the placeholder)."
    creds = _load_credentials(root, config)
    if creds is None:
        return False, "Credentials not loaded (missing/invalid service-account file)."
    try:
        service = build("sheets", "v4", credentials=creds)
        meta = service.spreadsheets().get(spreadsheetId=sid).execute()
        title = meta.get("properties", {}).get("title", "(untitled)")
        return True, f"Connected to spreadsheet '{title}'."
    except Exception as error:
        return False, f"Connection failed: {error}"


def _build_rows(businesses, run_id, updated):
    rows = []
    for b in businesses:
        rows.append([
            run_id,
            b.get("name", "") or "",
            b.get("category", "") or "",
            b.get("address", "") or "",
            b.get("city", "") or "",
            b.get("phone", "") or "",
            b.get("website", "") or "",
            b.get("latitude", "") or "",
            b.get("longitude", "") or "",
            b.get("provider", "") or "",
            b.get("provider_id", "") or "",
            b.get("rating", "") or "",
            b.get("review_count", "") or "",
            updated,
        ])
    return rows


def _write_tab(service, spreadsheet_id, tab_name, values):
    """Replace a tab's cell values from A1, including stale trailing rows."""
    tab_name = str(tab_name or "").strip()
    if not tab_name or any(ord(char) < 32 for char in tab_name):
        raise ValueError("Google Sheets tab names must be non-empty and contain no control characters")
    escaped_name = tab_name.replace("'", "''")
    range_name = f"'{escaped_name}'!A:Z"
    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id, range=range_name, body={}
    ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id, range=f"'{escaped_name}'!A1",
        valueInputOption="RAW", body={"values": values},
    ).execute()
    return True


def sync_to_google_sheets(businesses, run_id, root):
    """Sync businesses for a run. True only on a real successful write."""
    print("LOXORA GOOGLE SHEETS SYNC")
    config = _load_config(root)
    if config is None:
        return False
    sid = _spreadsheet_id(config)
    if not sid or sid == PLACEHOLDER_ID:
        print("ERROR: configure your own spreadsheet_id in config/google_sheets_config.json")
        print("(or set GOOGLE_SPREADSHEET_ID). Never commit a real ID to the repo.")
        return False
    creds = _load_credentials(root, config)
    if not GOOGLE_AVAILABLE or creds is None:
        print("RUNNING IN SIMULATION MODE (no actual Google Sheets API calls).")
        print(f"Would sync {len(businesses)} businesses for run {run_id}.")
        print("To enable real sync: install requirements, place your service-account")
        print("JSON at config/google_service_account.json, share your Sheet with its client_email.")
        return False
    tabs = config.get("tabs", {}) or {}
    businesses_tab = tabs.get("all_businesses", "ALL BUSINESSES")
    control_tab = tabs.get("control", "CONTROL")
    if not isinstance(businesses_tab, str) or not isinstance(control_tab, str):
        print("ERROR: tabs.all_businesses and tabs.control must be text values.")
        return False
    if businesses_tab.strip().casefold() == control_tab.strip().casefold():
        print("ERROR: the business and control tabs must have different names.")
        return False
    manifest = _load_manifest(root, run_id)
    updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        service = build("sheets", "v4", credentials=creds)
        rows = _build_rows(businesses, run_id, updated)
        _write_tab(service, sid, businesses_tab, [COLUMNS] + rows)
        print(f"Updated tab '{businesses_tab}': {len(rows)} rows")
        control_values = [
            ["Setting", "Value"],
            ["Run ID", run_id],
            ["City", manifest.get("city", "")],
            ["Category", manifest.get("category", "")],
            ["Provider", manifest.get("provider", "")],
            ["Businesses Discovered", str(manifest.get("discovered_raw", ""))],
            ["Unique Records", str(len(businesses))],
            ["Last Updated", updated],
            ["Export Status", "Completed"],
        ]
        _write_tab(service, sid, control_tab, control_values)
        print(f"Updated tab '{control_tab}'")
    except Exception as error:
        print(f"ERROR syncing to Google Sheets: {error}")
        return False
    print("Sync completed successfully.")
    return True
