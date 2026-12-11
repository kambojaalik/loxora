# LOXORA

**Discover. Collect. Connect.**

Open-source city-based business discovery and Google Sheets export tool with pluggable data providers.

LOXORA discovers businesses using OpenStreetMap Overpass or imports a CSV you own or are authorized to use. It cleans and deduplicates records, saves each discovery as a local run, and can export a run to your own Google Sheet. It does not use Google Maps scraping or automate outreach.

## Requirements

- Python 3.11 or newer
- Internet access for Overpass queries and Google Sheets export
- Google Sheets credentials only if you want to export to Sheets

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`.

## Discover businesses

Use OpenStreetMap Overpass (the default provider):

```bash
python app_main.py discover "Fazilka, Punjab" --category "Bakeries"
```

Or import the included sample CSV without credentials or network access:

```bash
python app_main.py discover "Fazilka, Punjab" --category "Bakeries" --provider csv --csv sample_businesses.csv
```

CSV files should have a `name` column. `category`, `address`, `phone`, `website`, `latitude`, and `longitude` are also recognized. Each command prints the cleaned, deduplicated records and stores a run under `data/runs/`.

## Manage runs

```bash
python app_main.py list-runs
python app_main.py delete-run <RUN_ID> --dry-run
python app_main.py delete-run <RUN_ID>
```

Deletion first previews files owned by the selected run. The dry run removes nothing; interactive deletion requires typing `DELETE`. Google Sheet rows are not deleted.

## Google Sheets export (optional)

Each user must configure their own Google Cloud service account and spreadsheet. The repository contains templates only; it does not include credentials or a spreadsheet ID.

1. Enable the Google Sheets API in a Google Cloud project and create a service account key JSON.
2. Copy `config/google_sheets_config.example.json` to `config/google_sheets_config.json` and enter your spreadsheet ID.
3. Save your service-account JSON as `config/google_service_account.json` (or set `GOOGLE_SERVICE_ACCOUNT_FILE`).
4. Share your spreadsheet with the service account email as an editor.
5. Export a specific run with `python app_main.py export-run <RUN_ID>`, or use `python app_main.py export-latest`.

Both local config files are ignored by Git. Never commit them. Connectivity is checked during a real export.

## OpenStreetMap attribution and license

The Overpass provider queries data from OpenStreetMap contributors. Attribute derived data as **© OpenStreetMap contributors** and link to the [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Do not imply OpenStreetMap endorsement. Follow the [Overpass API usage policy](https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances) and the [OpenStreetMap terms](https://www.openstreetmap.org/about/terms); public service availability and rate limits apply. CSV data remains subject to the rights and terms that apply to the source data.

## Development

```bash
python -m unittest discover -s tests -v
```

The tests use Python's standard `unittest` framework. Dependencies are listed in `requirements.txt`.

## License

LOXORA source code is released under the MIT License. Third-party dependencies retain their own licenses; current direct dependencies use Apache-2.0 and BSD-3-Clause licenses. OpenStreetMap data is separately licensed under ODbL 1.0.
