#!/usr/bin/env python
"""LOXORA — city-based business discovery and Google Sheets export."""

import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from loxora_core.cleaner import clean_business
from loxora_core.deduplicator import deduplicate_businesses
from loxora_core.sheets_writer import sync_to_google_sheets, test_connection
from providers import get_available_providers
from providers.base import ProviderError
from providers.overpass_provider import CATEGORY_TAGS
from run_manager import (
    create_run_manifest,
    delete_run,
    delete_run_files,
    get_run_manifest,
    list_runs,
    run_dir,
    write_json_atomic,
)

PROVIDERS = get_available_providers()


def print_header(title):
    print("\n" + "=" * 70)
    print(title.center(70))
    print("=" * 70, flush=True)


def cmd_discover(args):
    city = args.city.strip()
    category = args.category.strip()
    if not city:
        print("ERROR: enter a city or place name.")
        return 2
    if not category:
        print("ERROR: enter a business category.")
        return 2
    if args.provider != "csv" and args.csv:
        print("ERROR: --csv is only valid with --provider csv.")
        return 2

    provider = PROVIDERS[args.provider]
    print_header(f"Discover businesses in {city}")
    print(f"Category: {category}\nProvider: {args.provider}")
    try:
        if args.provider == "csv":
            businesses = provider.discover(city, category, csv_path=args.csv)
        else:
            businesses = provider.discover(city, category)
    except ProviderError as error:
        print(f"ERROR: {error}")
        return 1

    cleaned = [
        clean_business(record, default_city=city, default_category=category)
        for record in businesses
    ]
    unique = deduplicate_businesses(cleaned)
    print(f"\nFound {len(businesses)} source records; {len(unique)} remain after cleaning and deduplication.")
    for index, business in enumerate(unique, 1):
        print(f"\n{index}. {business['name']}")
        for label, key in (("Category", "category"), ("Address", "address"),
                           ("Phone", "phone"), ("Website", "website")):
            if business.get(key):
                print(f"   {label}: {business[key]}")

    run_id = str(uuid.uuid4())
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    directory = run_dir(run_id, PROJECT_ROOT)
    try:
        write_json_atomic(directory / "unique_businesses.json", unique)
        create_run_manifest(
            run_id, city, category, args.provider, now,
            len(businesses), len(unique), "pending", PROJECT_ROOT,
        )
    except OSError as error:
        print(f"ERROR: could not save this run locally: {error}")
        return 1

    print(f"\nRun ID: {run_id}\nSaved: {directory}")
    print("\nNext steps:")
    print("  python app_main.py list-runs")
    print(f"  python app_main.py export-run {run_id}")
    print(f"  python app_main.py delete-run {run_id} --dry-run")
    return 0


def _export_run_id(run_id, force=False):
    manifest = get_run_manifest(run_id, PROJECT_ROOT)
    if manifest is None:
        print(f"ERROR: no run found with ID '{run_id}'.")
        print("Use `python app_main.py list-runs` to see available runs.")
        return 1
    if manifest.get("export_status") == "completed" and not force:
        print(f"Run {manifest['run_id']} was already exported. Use --force to replace its data again.")
        return 0

    business_path = run_dir(manifest["run_id"], PROJECT_ROOT) / "unique_businesses.json"
    if business_path.is_symlink() or not business_path.is_file():
        print(f"ERROR: run data is missing or unsafe: {business_path}")
        return 1
    try:
        businesses = json.loads(business_path.read_text(encoding="utf-8"))
        if not isinstance(businesses, list):
            raise ValueError("run data must contain a JSON list")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        print(f"ERROR: could not read run data: {error}")
        return 1

    print_header("Google Sheets export")
    print(f"Run: {manifest['run_id']}\nCity: {manifest.get('city', '')}\nBusinesses: {len(businesses)}")
    success = sync_to_google_sheets(businesses, manifest["run_id"], PROJECT_ROOT)
    manifest["export_status"] = "completed" if success else "failed"
    if success:
        manifest["exported_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        write_json_atomic(run_dir(manifest["run_id"], PROJECT_ROOT) / "manifest.json", manifest)
    except OSError as error:
        print(f"WARNING: export ran, but run status could not be saved: {error}")
    if success:
        print("Export completed. Tabs updated: CONTROL and ALL BUSINESSES.")
        return 0
    print("Export did not complete. Check the Sheets setup and the message above.")
    return 1


def cmd_export_latest(args):
    runs = list_runs(PROJECT_ROOT)
    if not runs:
        print("ERROR: no valid runs found. Discover businesses first.")
        return 1
    return _export_run_id(runs[0]["run_id"], args.force)


def cmd_export_run(args):
    return _export_run_id(args.run_id, args.force)


def cmd_list_runs(args):
    runs = list_runs(PROJECT_ROOT)
    if not runs:
        print("No runs found.")
        return 0
    print(f"{'Run ID':<38} {'City':<20} {'Category':<24} {'Provider':<11} {'Raw':<6} {'Unique':<7} Export")
    print("-" * 119)
    for record in runs:
        print(f"{record.get('run_id',''):<38} {record.get('city','')[:18]:<20} "
              f"{record.get('category','')[:22]:<24} {record.get('provider','')[:9]:<11} "
              f"{record.get('discovered_raw',0):<6} {record.get('unique_records',0):<7} "
              f"{record.get('export_status','pending')}")
    return 0


def _format_bytes(size):
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def perform_deletion(run_id, root):
    """Compatibility wrapper; deletion remains confined in run_manager."""
    return delete_run_files(run_id, root)


def cmd_delete_run(args):
    manifest, plan = delete_run(args.run_id, PROJECT_ROOT)
    if manifest is None:
        print(f"ERROR: no safe run found with ID '{args.run_id}'.")
        return 1
    print_header("City run deletion preview")
    print(f"Run ID   : {manifest['run_id']}\nCity     : {manifest.get('city','')}\n"
          f"Category : {manifest.get('category','')}\nProvider : {manifest.get('provider','')}\n"
          f"Started  : {manifest.get('started_at','')}\nExport   : {manifest.get('export_status','pending')}")
    print("\nOnly these LOXORA-owned run files are eligible:")
    for rel, path, size, status in plan:
        print(f"  {status:<11} {rel} ({_format_bytes(size)})")
    print("Google Sheet rows are not deleted.")
    if args.dry_run:
        print("Dry run: no files removed.")
        return 0
    if any(item[3] == "unsafe-link" for item in plan):
        print("Deletion stopped because a run file is a symbolic link.")
        return 1
    if not any(item[3] == "present" for item in plan):
        print("There are no run files to delete.")
        return 0
    if not args.yes:
        try:
            answer = input("Type DELETE to remove only this run's files: ").strip()
        except EOFError:
            print("No confirmation received; nothing was deleted.")
            return 1
        if answer != "DELETE":
            print("Cancelled; nothing was deleted.")
            return 0

    result = perform_deletion(manifest["run_id"], PROJECT_ROOT)
    print(f"\nDeleted files: {result['deleted']}; skipped: {result['skipped']}.")
    print("Run manifest removed." if result["manifest_removed"] else "Run remains; see skipped files.")
    return 0 if result["manifest_removed"] else 1


def cmd_check_sheets(args):
    ok, message = test_connection(PROJECT_ROOT)
    print(message)
    return 0 if ok else 1


def cmd_list_providers(args):
    for name, provider in sorted(PROVIDERS.items()):
        print(f"{name}: {provider.name}")
        print(f"  License/data: {provider.license}")
        print(f"  Attribution: {provider.attribution}")
        print(f"  Limits: {provider.rate_limit or 'Provider terms apply'}")
        print(f"  Terms: {provider.terms_url or 'User must confirm rights for imported data'}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="loxora",
        description="LOXORA — Discover. Collect. Connect. Authorized city-based business discovery.",
    )
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("discover", help="Discover businesses in a city/category")
    p.add_argument("city", help="City and region, e.g. 'Fazilka, Punjab'")
    p.add_argument("--category", required=True, help=f"Business category; Overpass categories: {', '.join(sorted(CATEGORY_TAGS))}")
    p.add_argument("--provider", choices=sorted(PROVIDERS), default="overpass")
    p.add_argument("--csv", metavar="FILE", help="CSV you own or are authorized to use (CSV provider only)")

    p = sub.add_parser("export-latest", help="Export the newest run to Google Sheets")
    p.add_argument("--force", action="store_true", help="Replace data for a run already exported")

    p = sub.add_parser("export-run", help="Export one run to Google Sheets")
    p.add_argument("run_id")
    p.add_argument("--force", action="store_true")

    sub.add_parser("list-runs", help="List local discovery runs")

    p = sub.add_parser("delete-run", help="Preview and safely delete one local run")
    p.add_argument("run_id")
    p.add_argument("--dry-run", action="store_true", help="Preview without deleting")
    p.add_argument("--yes", action="store_true", help="Confirm deletion after the preview (non-interactive)")

    sub.add_parser("check-sheets", help="Check the configured spreadsheet and credentials")
    sub.add_parser("list-providers", help="Show supported providers, licenses, attribution, and limits")

    args = parser.parse_args(argv)
    if args.command == "discover":
        return cmd_discover(args)
    if args.command == "export-latest":
        return cmd_export_latest(args)
    if args.command == "export-run":
        return cmd_export_run(args)
    if args.command == "list-runs":
        return cmd_list_runs(args)
    if args.command == "delete-run":
        return cmd_delete_run(args)
    if args.command == "check-sheets":
        return cmd_check_sheets(args)
    if args.command == "list-providers":
        return cmd_list_providers(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
