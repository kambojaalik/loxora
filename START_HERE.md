# LOXORA — Start here (Windows)

LOXORA discovers businesses from OpenStreetMap Overpass or imports a CSV you own or are authorized to use. It cleans and deduplicates records, keeps local city/category run history, and can export selected runs to your own Google Sheet. It does not scrape Google Maps.

## 1. Install Python and LOXORA

Install Python 3.11 or later from [python.org](https://www.python.org/downloads/windows/). In PowerShell:

```powershell
git clone https://github.com/kambojaalik/loxora.git
Set-Location loxora
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If activation is blocked, use `.\.venv\Scripts\python.exe` for commands instead. Docker Desktop is not required.

## 2. Discover from OpenStreetMap

```powershell
python app_main.py discover "Fazilka, Punjab" --category "Bakeries"
```

LOXORA makes one targeted Overpass request for the city/category. Public service limits apply. Results depend on local OpenStreetMap coverage; wait before retrying rate-limit or timeout errors.

## 3. Try an authorized CSV

The sample works offline and needs no credentials:

```powershell
python app_main.py discover "Fazilka, Punjab" --category "Bakeries" --provider csv --csv sample_businesses.csv
```

For your own CSV, include a `name` (or `business_name`, `business`, or `title`) column. Other recognized fields are category, address, phone, website, latitude, and longitude. Import only data you own or have permission to use.

## 4. List and manage runs

```powershell
python app_main.py list-runs
python app_main.py delete-run <RUN_ID> --dry-run
python app_main.py delete-run <RUN_ID>
```

Review the preview. Normal deletion requires typing `DELETE`; only the selected run's own local files are removed. Google Sheet rows and the source CSV are left alone.

## 5. Optional Google Sheets export

Export needs your own Sheets API configuration and service-account JSON. Follow **Google Sheets export** in `README.md`; then check your setup and export:

```powershell
python app_main.py check-sheets
python app_main.py export-run <RUN_ID>
```

No Google Maps or Foursquare API key is used. Keep real spreadsheet IDs and service-account keys out of Git.

## Help

```powershell
python app_main.py --help
python app_main.py list-providers
python -m unittest discover -s tests -v
```

See `README.md` for provider terms, attribution, configuration variables, and troubleshooting.
