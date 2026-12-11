#!/usr/bin/env python
"""LOXORA - Open-source city-based business discovery and Google Sheets export tool."""

import argparse
import json
import os
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from providers.overpass_provider import discover_overpass
from providers.csv_import import discover_csv
from loxora_core.cleaner import clean_business
from loxora_core.deduplicator import deduplicate_businesses
from loxora_core.sheets_writer import sync_to_google_sheets
from run_manager import (
    list_runs, create_run_manifest, get_run_manifest, delete_run,
    mark_owned_files,
)

PROVIDERS = {"overpass": discover_overpass, "csv": discover_csv}

CATEGORIES = [
    "interior designers", "architects", "builders", "real estate",
    "property dealers", "salons", "beauty parlours", "gyms", "restaurants",
    "cafes", "clothing stores", "jewellery stores", "furniture stores",
    "home decor", "dentists", "clinics", "photographers",
    "coaching institutes", "car dealers", "bakeries",
]


def print_header(title):
    print()
    print("=" * 70)
    print(title.center(70))
    print("=" * 70, flush=True)


def cmd_discover(args):
    city = args.city.strip()
    category = (args.category or CATEGORIES[0]).strip() or "general"
    provider_name = args.provider
    print(f"LOXORA - Discover businesses in {city}")
    print(f"Category: {category}")
    print(f"Provider: {provider_name}\n")

    if provider_name == "csv":
        if not args.csv:
            print("ERROR: --csv required when provider is 'csv'")
            return 1
        if not os.path.exists(args.csv):
            print(f"ERROR: CSV file not found: {args.csv}")
            return 1
        businesses = discover_csv(args.csv, category, city)
    else:
        businesses = discover_overpass(category, city)

    if not businesses:
        print("No businesses found. Try a different category or city name.")
        return 0

    print(f"Found {len(businesses)} raw businesses\n")
    cleaned = [clean_business(b) for b in businesses]
    print(f"Cleaned {len(cleaned)} businesses\n")
    unique = deduplicate_businesses(cleaned)
    print(f"After deduplication: {len(unique)} unique businesses\n")

    for i, b in enumerate(unique, 1):
        print(f"  {i}. {b.get('name') or 'Unknown'}")
        if b.get("address"):
            print(f"     Address: {b['address']}")
        if b.get("phone"):
            print(f"     Phone: {b['phone']}")
        for k in ("category", "website", "latitude", "longitude"):
            if b.get(k):
                print(f"     {k}: {b[k]}")
        print()

    run_id = str(uuid.uuid4())
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    runs_dir = PROJECT_ROOT / "data" / "runs" / f"run-{run_id}"
    runs_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": run_id, "city": city, "category": category,
        "provider": provider_name, "date": now, "started_at": now,
        "discovered_raw": len(businesses), "unique_records": len(unique),
        "export_status": "pending",
    }
    (runs_dir / "unique_businesses.json").write_text(
        json.dumps(unique, indent=2, ensure_ascii=False), encoding="utf-8")
    (runs_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    create_run_manifest(run_id, city, category, provider_name, now,
                        len(businesses), len(unique), "pending", PROJECT_ROOT)

    print(f"Run ID: {run_id}")
    print(f"Saved to: {runs_dir}\n")
    print("Next steps:")
    print("  python app_main.py export-latest")
    print("  python app_main.py list-runs")
    print(f"  python app_main.py delete-run {run_id} --dry-run")
    return 0


def _export_run_id(run_id, force=False):
    manifest = get_run_manifest(run_id, PROJECT_ROOT)
    if not manifest:
        print(f"ERROR: No run found with ID '{run_id}'")
        print("Use `python app_main.py list-runs` to see available runs.")
        return 1
    if manifest.get("export_status") == "completed" and not force:
        print(f"Run {run_id} already exported. Use --force to re-export.")
        return 0
    print(f"Exporting run {run_id} to Google Sheets...")
    print(f"City: {manifest.get('city', 'unknown')}  Provider: {manifest.get('provider', 'unknown')}")
    biz_path = PROJECT_ROOT / "data" / "runs" / f"run-{run_id}" / "unique_businesses.json"
    if not biz_path.exists():
        print(f"ERROR: unique_businesses.json not found for run {run_id}")
        return 1
    businesses = json.loads(biz_path.read_text(encoding="utf-8"))
    print(f"Businesses to export: {len(businesses)}")
    success = sync_to_google_sheets(businesses, run_id, PROJECT_ROOT)
    manifest["export_status"] = "completed" if success else "failed"
    if success:
        manifest["exported_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    (PROJECT_ROOT / "data" / "runs" / f"run-{run_id}" / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    if success:
        print("Export completed successfully.")
        print("Tabs updated: CONTROL, ALL BUSINESSES")
    else:
        print("Export failed (simulation or config). Check your Google Sheets configuration.")
    return 0 if success else 1


def cmd_export_latest(args):
    runs_dir = PROJECT_ROOT / "data" / "runs"
    if not runs_dir.exists():
        print("ERROR: No runs found. Run discover first.")
        return 1
    folders = sorted(runs_dir.glob("run-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not folders:
        print("ERROR: No run folders found.")
        return 1
    return _export_run_id(folders[0].name[4:], args.force)


def cmd_export_run(args):
    return _export_run_id(args.run_id, args.force)


def cmd_list_runs(args):
    runs = list_runs(PROJECT_ROOT)
    if not runs:
        print("No runs found.")
        return 0
    print(f"{'Run ID':<38} {'City':<20} {'Category':<24} {'Provider':<11} {'Disc':<6} {'Uniq':<6} {'Export'}")
    print("-" * 115)
    for r in runs:
        print(f"{str(r.get('run_id',''))[:36]:<38} {str(r.get('city',''))[:18]:<20} "
              f"{str(r.get('category',''))[:22]:<24} {str(r.get('provider',''))[:9]:<11} "
              f"{str(r.get('discovered_raw','?')):<6} {str(r.get('unique_records','?')):<6} "
              f"{r.get('export_status','pending')}")
    return 0


def _format_bytes(num):
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024:
            return f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


def perform_deletion(run_id, root):
    manifest_path = Path(root) / "data" / "runs" / f"run-{run_id}" / "manifest.json"
    result = {"deleted": 0, "moved_to_backup": 0, "skipped_missing": 0,
              "skipped_elsewhere": 0, "skipped_application": 0,
              "manifest_removed": 0, "skipped_details": []}
    if not manifest_path.exists():
        return result
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for rel in mark_owned_files(manifest, root):
        target = Path(root) / rel
        try:
            if not target.exists():
                result["skipped_missing"] += 1
                continue
            parts = [p for p in target.parent.parts]
            if any(p in ("engine", "analysis", "outreach", "research", "api") for p in parts):
                result["skipped_application"] += 1
                result["skipped_details"].append(str(target))
                continue
            if target.suffix == ".bak":
                backup_dir = Path(root) / "data" / "backups" / f"run_{run_id}"
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(target), str(backup_dir / target.name))
                result["moved_to_backup"] += 1
                continue
            target.unlink()
            result["deleted"] += 1
        except Exception:
            result["skipped_missing"] += 1
    try:
        manifest_path.unlink()
        result["manifest_removed"] = 1
    except Exception:
        pass
    # Remove the now-empty run folder if possible (owned by this run only).
    try:
        manifest_path.parent.rmdir()
    except Exception:
        pass
    return result


def cmd_delete_run(args):
    run_id = args.run_id
    manifest, plan = delete_run(run_id, PROJECT_ROOT)
    if manifest is None:
        print(f"ERROR: No run found with ID '{run_id}'")
        print("Use `python app_main.py list-runs` to see available runs.")
        return 1
    present = sum(1 for item in plan if item[3] == "present")
    missing = sum(1 for item in plan if item[3] == "missing")
    print_header("CITY RUN PREVIEW")
    print(f"Run ID     : {run_id}")
    print(f"City       : {manifest.get('city', '')}")
    print(f"Category   : {manifest.get('category', '')}")
    print(f"Started    : {manifest.get('started_at', '')}")
    print(f"Provider   : {manifest.get('provider', '')}")
    print(f"Discovered : {manifest.get('discovered_raw', 0)}")
    print(f"Unique     : {manifest.get('unique_records', 0)}")
    print(f"Export     : {manifest.get('export_status', 'pending')}")
    print(f"Files owned: {present}")
    print(f"Missing    : {missing}\n")
    for rel, fpath, size, status in plan:
        print(f"  {status:<8} {fpath}  ({_format_bytes(size)})")
    print()
    print("Google Sheet rows are preserved by default (delete manually in Sheets if needed).")
    if args.dry_run:
        print("Dry run: no files removed.")
        return 0
    if present == 0:
        print("No files to delete.")
        return 0
    if not args.yes:
        answer = input("Delete these files? Type DELETE and press Enter: ").strip().upper()
        if answer != "DELETE":
            print("Aborted by user.")
            return 0
    result = perform_deletion(run_id, PROJECT_ROOT)
    print()
    print("=" * 70)
    print("DELETION REPORT")
    print("=" * 70)
    print(f"Run ID     : {run_id}")
    print(f"Files deleted       : {result['deleted']}")
    print(f"Moved to backups    : {result['moved_to_backup']}")
    print(f"Skipped missing     : {result['skipped_missing']}")
    print(f"Skipped elsewhere   : {result['skipped_elsewhere']}")
    print(f"Skipped application : {result['skipped_application']}")
    print(f"Manifest removed    : {result['manifest_removed']}")
    if result["skipped_details"]:
        print("Skipped (not owned / application code):")
        for name in result["skipped_details"]:
            print(f"  - {name}")
    remaining = get_run_manifest(run_id, PROJECT_ROOT)
    print("Run deleted: manifest removed." if remaining is None
          else "WARNING: run manifest still present (some files skipped).")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="loxora",
        description="LOXORA - Discover. Collect. Connect.\n"
                    "Open-source city-based business discovery and Google Sheets export tool.")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("discover", help="Discover businesses in a city/category")
    p.add_argument("city", help="City and state, e.g. 'Fazilka, Punjab'")
    p.add_argument("--category", default=None)
    p.add_argument("--provider", choices=sorted(PROVIDERS), default="overpass")
    p.add_argument("--csv", metavar="FILE")

    p = sub.add_parser("export-latest", help="Export the latest run to Google Sheets")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("export-run", help="Export a specific run to Google Sheets")
    p.add_argument("run_id")
    p.add_argument("--force", action="store_true")

    sub.add_parser("list-runs", help="List all completed city runs")

    p = sub.add_parser("delete-run", help="Safely delete a completed city run")
    p.add_argument("run_id")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 1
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
