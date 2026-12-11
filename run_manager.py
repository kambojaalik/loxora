"""Local city-run registry with path-confined, previewable deletion."""

import json
import os
import re
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.I)
_OWNED_FILENAMES = ("unique_businesses.json", "manifest.json")


def runs_dir(root=None):
    return (Path(root) if root else ROOT) / "data" / "runs"


def _normalize(run_id):
    rid = str(run_id or "").strip()
    if rid.lower().startswith("run-"):
        rid = rid[4:]
    if not _RUN_ID_PATTERN.fullmatch(rid):
        return ""
    try:
        return str(uuid.UUID(rid))
    except ValueError:
        return ""


def run_dir(run_id, root=None):
    normalized = _normalize(run_id)
    if not normalized:
        return None
    return runs_dir(root) / f"run-{normalized}"


def manifest_path(run_id, root=None):
    directory = run_dir(run_id, root)
    return directory / "manifest.json" if directory else None


def _safe_run_directory(directory, root=None):
    if directory is None or directory.is_symlink():
        return False
    base = Path(root) if root else ROOT
    data_path = base / "data"
    root_path = data_path / "runs"
    try:
        base_resolved = base.resolve(strict=False)
        expected_data = base_resolved / "data"
        expected_root = expected_data / "runs"
        if data_path.resolve(strict=False) != expected_data:
            return False
        if root_path.resolve(strict=False) != expected_root:
            return False
        resolved_root = expected_root
        resolved_dir = directory.resolve(strict=False)
        return resolved_dir.parent == resolved_root and resolved_dir.name == directory.name
    except (OSError, RuntimeError):
        return False


def get_run_manifest(run_id, root=None):
    """Return a valid run manifest or None; invalid IDs never form paths."""
    directory = run_dir(run_id, root)
    if not _safe_run_directory(directory, root):
        return None
    path = directory / "manifest.json"
    if path.is_symlink() or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or _normalize(data.get("run_id")) != directory.name[4:]:
        return None
    return data


def load_run(run_id, root=None):
    """Compatibility helper returning an empty mapping when absent."""
    return get_run_manifest(run_id, root) or {}


def list_runs(root=None):
    """Return valid manifests newest first; ignore links and malformed files."""
    base = runs_dir(root)
    if not base.is_dir() or base.is_symlink():
        return []
    entries = []
    for directory in base.glob("run-*"):
        if not _safe_run_directory(directory, root):
            continue
        manifest = get_run_manifest(directory.name[4:], root)
        if manifest:
            try:
                entries.append((directory.stat().st_mtime, manifest))
            except OSError:
                continue
    return [manifest for _, manifest in sorted(entries, key=lambda pair: pair[0], reverse=True)]


def mark_owned_files(manifest, root=None):
    """Return only canonical files the app itself creates for this run.

    Never trust paths stored inside a manifest: an edited/corrupt manifest
    must not redirect deletion to another run, config, or a path outside LOXORA.
    """
    run_id = _normalize(manifest.get("run_id", "")) if isinstance(manifest, dict) else ""
    if not run_id:
        return []
    prefix = f"data/runs/run-{run_id}/"
    return [prefix + name for name in _OWNED_FILENAMES]


def write_json_atomic(path, data):
    """Write JSON by replacing a temp file in the same directory."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as target:
            json.dump(data, target, indent=2, ensure_ascii=False)
            target.write("\n")
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def create_run_manifest(run_id, city, category, provider, date,
                        discovered, unique, export_status="pending", root=None):
    """Create or update metadata for one UUID-addressed run."""
    normalized = _normalize(run_id)
    if not normalized:
        raise ValueError("run_id must be a UUID")
    directory = run_dir(normalized, root)
    if not _safe_run_directory(directory, root):
        raise ValueError("run directory is unsafe")
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": normalized,
        "city": str(city),
        "category": str(category),
        "provider": str(provider),
        "date": str(date),
        "started_at": str(date),
        "status": "completed",
        "discovered_raw": int(discovered),
        "unique_records": int(unique),
        "export_status": str(export_status),
        "files": mark_owned_files({"run_id": normalized}, root),
    }
    write_json_atomic(directory / "manifest.json", manifest)
    return manifest


def delete_run(run_id, root=None):
    """Build a preview for the current run's two app-owned JSON files."""
    manifest = get_run_manifest(run_id, root)
    if manifest is None:
        return None, []
    directory = run_dir(run_id, root)
    plan = []
    for rel in mark_owned_files(manifest, root):
        target = Path(root or ROOT) / Path(rel)
        if target.is_symlink():
            plan.append((rel, str(target), 0, "unsafe-link"))
        elif target.is_file():
            plan.append((rel, str(target), target.stat().st_size, "present"))
        else:
            plan.append((rel, str(target), 0, "missing"))
    return manifest, plan


def delete_run_files(run_id, root=None):
    """Delete only whitelisted files within the selected, non-linked run dir."""
    manifest = get_run_manifest(run_id, root)
    directory = run_dir(run_id, root)
    if manifest is None or not _safe_run_directory(directory, root):
        return {"deleted": 0, "skipped": 0, "manifest_removed": 0}

    result = {"deleted": 0, "skipped": 0, "manifest_removed": 0}
    for filename in _OWNED_FILENAMES:
        target = directory / filename
        if target.is_symlink():
            result["skipped"] += 1
            continue
        if not target.exists():
            continue
        try:
            if not target.is_file() or target.resolve().parent != directory.resolve():
                result["skipped"] += 1
                continue
            target.unlink()
            result["deleted"] += 1
            if filename == "manifest.json":
                result["manifest_removed"] = 1
        except OSError:
            result["skipped"] += 1
    try:
        directory.rmdir()
    except OSError:
        pass
    return result
