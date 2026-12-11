# LOXORA — Discover. Collect. Connect.

City-based business discovery using OpenStreetMap Overpass or a CSV you own or are authorized to use. Google Sheets export is optional and uses your own credentials and spreadsheet.

## Install

Install Python 3.11 or newer, open a terminal in the LOXORA folder, then run:

```bash
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

## Discover businesses

OpenStreetMap Overpass is the default provider:

```bash
python app_main.py discover "Fazilka, Punjab" --category "Bakeries"
```

Try the included sample CSV with no network access or credentials:

```bash
python app_main.py discover "Fazilka, Punjab" --category "Bakeries" --provider csv --csv sample_businesses.csv
```

CSV import requires a `name` column. Category, address, phone, website, latitude, and longitude are optional. Imported records are cleaned, deduplicated, displayed, and saved under `data/runs/`.

## List or delete a run

```bash
python app_main.py list-runs
python app_main.py delete-run <RUN_ID> --dry-run
python app_main.py delete-run <RUN_ID>
```

The dry run previews the selected run's files without deleting them. Interactive deletion asks you to type `DELETE`. Sheet rows are preserved.

## Export to your own Google Sheet (optional)

1. Enable the Google Sheets API and create your own Google Cloud service account.
2. Copy `config/google_sheets_config.example.json` to `config/google_sheets_config.json` and enter your spreadsheet ID.
3. Save your service account JSON as `config/google_service_account.json`.
4. Share your spreadsheet with the service account's email as an editor.
5. Run `python app_main.py export-run <RUN_ID>` or `python app_main.py export-latest`.

LOXORA does not provide credentials or a spreadsheet ID. Local credentials and configuration are excluded by `.gitignore`. See `README.md` for provider attribution, setup details, and troubleshooting.
