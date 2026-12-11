# LOXORA

**Discover. Collect. Connect.**

LOXORA is a local Python command-line application for city/category business discovery, authorized CSV import, data cleaning and deduplication, local run history, and optional Google Sheets export.

The supported discovery sources are:

- **OpenStreetMap Overpass**: queries OpenStreetMap business tags in a named administrative area. Data coverage varies; it is not a complete business directory.
- **CSV import**: imports a file you own or are authorized to use. The source's terms and attribution requirements remain your responsibility.

LOXORA does not scrape or export Google Maps content. It has no Instagram, WhatsApp, lead-scoring, or marketing automation features.

## Requirements and Docker

- Windows 10/11, macOS, or Linux
- Python 3.11 or newer
- Internet access for Overpass discovery or a real Google Sheets export
- A Google service-account credential only if you enable Sheets export

**Docker Desktop is not required.** LOXORA is a local CLI that directly queries the configured Overpass endpoint and stores runs in its project folder. A separate Docker service does not improve this workflow; containerizing it would add volume and credential handling without adding a required service. No Docker image is included.

## Install on Windows

Install Python 3.11+ from [python.org](https://www.python.org/downloads/windows/) and select the option to add Python to PATH. Open PowerShell and run:

```powershell
git clone https://github.com/kambojaalik/loxora.git
Set-Location loxora
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python app_main.py --help
```

If PowerShell blocks activation, keep the environment isolated and run the venv's interpreter directly instead:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app_main.py --help
```

macOS/Linux setup:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Discover businesses

The default provider is Overpass. Use a specific city and supported category:

```powershell
python app_main.py discover "Fazilka, Punjab" --category "Bakeries"
```

See supported providers, licenses, attribution and service limits:

```powershell
python app_main.py list-providers
```

Overpass categories are mapped to OpenStreetMap tags. Available values include `interior designers`, `architects`, `builders`, `real estate`, `property dealers`, `salons`, `beauty parlours`, `gyms`, `restaurants`, `cafes`, `clothing stores`, `jewellery stores`, `furniture stores`, `home decor`, `dentists`, `clinics`, `photographers`, `coaching institutes`, `car dealers`, and `bakeries`. Category matching depends on community mapping and may return few or no records. Add a region/country in the city field when a name is ambiguous.

### Overpass configuration and limits

By default, LOXORA sends one category-scoped query to `https://overpass-api.de/api/interpreter`. To use another Overpass instance, set `LOXORA_OVERPASS_URL` in the shell before running LOXORA. HTTPS is required for remote endpoints; HTTP is accepted only for localhost. Optional `LOXORA_USER_AGENT` overrides the descriptive default user-agent. LOXORA does not automatically retry rate-limited requests.

Public Overpass servers are community infrastructure with capacity and usage limits. Keep searches targeted, wait before retrying HTTP 429/504 errors, and follow the [Overpass API usage guidance](https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances). Results may omit businesses without matching OSM tags or administrative boundaries.

## Import an authorized CSV

Use the included sample without network access or credentials:

```powershell
python app_main.py discover "Fazilka, Punjab" --category "Bakeries" --provider csv --csv sample_businesses.csv
```

CSV import recognizes `name`, `business_name`, `business`, or `title` as the required name column. Category, address, phone, website, latitude, and longitude are optional; values supplied on the command line fill the city and missing category. Blank names are skipped. LOXORA does not copy or delete your source CSV.

## Cleaning and deduplication

Each record is normalized to name, category, address, city, phone, website, coordinates, provider, provider ID, rating, and review count. Null-like values become blank; missing ratings/reviews are never invented. Duplicates are removed in source order by matching provider ID, normalized phone (7+ digits), or normalized name plus address.

Each run is saved under `data/runs/run-<UUID>/`. The run manifest records city, category, provider, timestamp, record counts, and export status. Generated run files are local and ignored by Git.

## Run history and safe deletion

```powershell
python app_main.py list-runs
python app_main.py delete-run <RUN_ID> --dry-run
python app_main.py delete-run <RUN_ID>
```

The dry run shows the files owned by that run and deletes nothing. Normal deletion prints the same preview and requires typing `DELETE`. `--yes` may be used for non-interactive use only after reviewing the printed preview. Deletion is restricted to the selected UUID's run directory and the two files LOXORA creates there; paths from a manifest are never trusted. Sheet rows are not deleted.

## Google Sheets export (optional)

No Google Maps API key, Foursquare key, user OAuth flow, or separate Google Drive API access is needed. For export, each user supplies:

1. A Google Cloud project with the Google Sheets API enabled.
2. A service account key JSON saved locally as `config/google_service_account.json` (or its path set in `GOOGLE_SERVICE_ACCOUNT_FILE`).
3. The target spreadsheet ID in `config/google_sheets_config.json` or `GOOGLE_SPREADSHEET_ID`.
4. Editor access for the service account email on that spreadsheet.

Start from the safe template:

```powershell
Copy-Item config/google_sheets_config.example.json config/google_sheets_config.json
notepad config/google_sheets_config.json
```

The service account is authorized with the Sheets API scope `https://www.googleapis.com/auth/spreadsheets`, the single scope required for reading spreadsheet metadata and writing cell values. Its identity can access only spreadsheets shared with it. Keep the private key and real spreadsheet ID local; both local config files are ignored by Git. Never paste credentials into issues or commit them.

Before export, verify the connection:

```powershell
python app_main.py check-sheets
```

Export a run:

```powershell
python app_main.py export-run <RUN_ID>
python app_main.py export-latest
```

LOXORA replaces cell values in only the configured `ALL BUSINESSES` and `CONTROL` tabs; it clears stale trailing rows in those tabs but does not change other spreadsheet tabs or delete a run's Google Sheet rows when local run data is deleted. Re-export a completed run only with `--force`.

Automated tests use a temporary placeholder config and mocked Google API calls; they never use real credentials or a real spreadsheet. `check-sheets` is the live connection check for a user's own configured sheet.

## Attribution and licenses

Overpass results are OpenStreetMap data. Provide attribution as **© OpenStreetMap contributors** and observe the [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Do not imply OpenStreetMap endorsement. The public endpoint is a service operated separately from LOXORA; comply with its terms and capacity limits. Imported CSV data remains subject to its original rights and terms.

LOXORA is MIT-licensed. Direct Python dependencies are `requests`, `google-auth`, `google-auth-httplib2`, and `google-api-python-client`; their licenses are listed in the respective package metadata (the direct dependencies use Apache-2.0). The OSM data license is separate from the code license.

## Troubleshooting

- **PowerShell cannot find Python:** install Python 3.11+, enable the Python installer’s PATH option, and reopen PowerShell; verify with `python --version`.
- **Activation blocked:** use `.\.venv\Scripts\python.exe` as shown above; do not weaken the system execution policy.
- **No Overpass results:** verify the place spelling and region, try a mapped category, and remember OSM coverage is incomplete.
- **HTTP 429, 502, 503, or 504 from Overpass:** the public server may be busy or limiting requests. Wait before retrying; LOXORA intentionally does not loop/retry.
- **CSV rejected:** check that the header includes one of the supported name fields and that the file is UTF-8 or UTF-8 with BOM.
- **Sheets connection fails:** run `python app_main.py check-sheets`; verify the Sheets API is enabled, spreadsheet ID is exact, service-account JSON is valid, and the sheet is shared with the service account as Editor.
- **A spreadsheet tab is missing:** create tabs named `ALL BUSINESSES` and `CONTROL`, or set their names under `tabs` in your local configuration.
- **Run deletion refuses:** inspect the dry-run output. LOXORA refuses symbolic links and malformed run IDs rather than following paths outside a run.

## Development

Run the offline unit and functional tests:

```powershell
python -m unittest discover -s tests -v
```

Tests mock Overpass and Google APIs; they do not send live discovery requests. A live Overpass check is optional and should be a single targeted query respecting the public service guidance. Google Sheets tests are safe mocks; `check-sheets` requires a user's own configuration.
