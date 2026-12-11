"""LOXORA run registry — one manifest per completed city run.

Each run lives in data/runs/run-<uuid>/ with a manifest.json recording:
run_id, city, category, date/time, provider, discovered count,
unique count, export status, and the exact files the run owns.
Safe deletion uses only that owned-file list.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "data" / "processed"
RAW_DIR = ROOT / "data" / "raw"


def runs_dir(root=None):
    base = Path(root) if root else ROOT
    return base / "data" / "runs"


def _normalize(run_id):
    rid = str(run_id or "").strip()
    if rid.startswith("run-"):
        rid = rid[4:]
    return rid


def manifest_path(run_id, root=None):
    return runs_dir(root) / f"run-{_normalize(run_id)}" / "manifest.json"


def get_run_manifest(run_id, root=None):
    """Return the manifest dict for a run, or None if not found."""
    path = manifest_path(run_id, root)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def load_run(run_id, root=None):
    """Like get_run_manifest but returns {} when missing (compat helper)."""
    return get_run_manifest(run_id, root) or {}


def list_runs(root=None):
    """Every run manifest, newest first."""
    base = runs_dir(root)
    if not base.exists():
        return []
    manifests = []
    for path in sorted(base.glob("run-*/manifest.json"),
                       key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                manifests.append(data)
        except Exception:
            continue
    return manifests


def mark_owned_files(manifest, root=None):
    """Relative (posix) paths of files this run exclusively owns."""
    base = Path(root) if root else ROOT
    run_id = _normalize(manifest.get("run_id", ""))
    owned = []

    def add(rel):
        rel = str(rel).replace("\\", "/")
        if rel and rel not in owned:
            owned.append(rel)

    run_rel = f"data/runs/run-{run_id}"
    add(f"{run_rel}/manifest.json")
    add(f"{run_rel}/unique_businesses.json")

    for key in ("raw_file", "input_csv"):
        raw = manifest.get(key, "") or ""
        if raw:
            p = Path(raw)
            try:
                add(str(p.resolve().relative_to(base)).replace("\\", "/"))
            except Exception:
                add(f"data/raw/{p.name}")

    for entry in manifest.get("files", []) or []:
        add(entry)

    return owned


def create_run_manifest(run_id, city, category, provider, date,
                        discovered, unique, export_status="pending", root=None):
    """Create (or update) a run manifest. Returns the manifest dict."""
    base = Path(root) if root else ROOT
    path = manifest_path(run_id, base)
    path.parent.mkdir(parents=True, exist_ok=True)

    existing = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(existing, dict):
                existing = {}
        except Exception:
            existing = {}

    manifest = dict(existing)
    manifest.update({
        "run_id": _normalize(run_id),
        "city": city,
        "category": category,
        "provider": provider,
        "date": date,
        "started_at": date,
        "discovered_raw": discovered,
        "unique_records": unique,
        "export_status": export_status,
    })
    manifest["files"] = mark_owned_files(manifest, base)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def delete_run(run_id, root=None):
    """Build a deletion preview plan for a run.

    Returns (manifest, plan) where plan items are
    (filename, filepath_str, size_bytes, "present"/"missing").
    Returns (None, []) if the run does not exist. Removes nothing.
    """
    base = Path(root) if root else ROOT
    manifest = get_run_manifest(run_id, base)
    if manifest is None:
        return None, []

    plan = []
    for rel in mark_owned_files(manifest, base):
        target = base / rel
        if target.exists():
            size = target.stat().st_size
            plan.append((rel, str(target), size, "present"))
        else:
            plan.append((rel, str(target), 0, "missing"))
    return manifest, plan
