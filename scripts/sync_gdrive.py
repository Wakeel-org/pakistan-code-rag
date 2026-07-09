#!/usr/bin/env python3
"""Sync a Google Drive folder into the local corpus directory.

Reads folder IDs and sample manifest from `.env` (see `.env.example`).

Supports:
  1. rclone (private folders)
  2. gdown (public folders — "Anyone with the link")
  3. --sample: download a small mixed-format test set from GDRIVE_SAMPLE_SOURCES

Examples:
  python scripts/sync_gdrive.py --sample
  python scripts/sync_gdrive.py --method gdown
  python scripts/sync_gdrive.py --method rclone
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _sample_sources() -> list[dict[str, str]]:
    raw = _env("GDRIVE_SAMPLE_SOURCES")
    if not raw:
        print("GDRIVE_SAMPLE_SOURCES is not set in .env", file=sys.stderr)
        sys.exit(1)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"Invalid GDRIVE_SAMPLE_SOURCES JSON in .env: {exc}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(data, list) or not data:
        print("GDRIVE_SAMPLE_SOURCES must be a non-empty JSON array in .env", file=sys.stderr)
        sys.exit(1)
    return data


def _run(cmd: list[str]) -> int:
    print("$", " ".join(cmd), flush=True)
    return subprocess.call(cmd)


def sync_rclone(remote_path: str, output_dir: Path) -> int:
    if shutil.which("rclone") is None:
        print(
            "rclone not found. Install with: brew install rclone\n"
            "Then configure once: rclone config",
            file=sys.stderr,
        )
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    return _run(
        [
            "rclone",
            "sync",
            remote_path,
            str(output_dir),
            "--progress",
            "--transfers",
            "8",
            "--checkers",
            "16",
            "--drive-acknowledge-abuse",
        ]
    )


def sync_gdown(folder_id: str, output_dir: Path) -> int:
    if not folder_id:
        print("GDRIVE_FOLDER_ID is not set in .env", file=sys.stderr)
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    url = f"https://drive.google.com/drive/folders/{folder_id}"
    return _run(
        [
            sys.executable,
            "-m",
            "gdown",
            "--folder",
            url,
            "-O",
            str(output_dir),
        ]
    )


def sync_sample(output_dir: Path) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    code = 0
    for entry in _sample_sources():
        kind = entry.get("kind", "")
        drive_id = entry.get("id", "")
        if not drive_id:
            continue
        if kind == "folder":
            dest = output_dir / drive_id
            dest.mkdir(parents=True, exist_ok=True)
            rc = _run(
                [
                    sys.executable,
                    "-m",
                    "gdown",
                    "--folder",
                    f"https://drive.google.com/drive/folders/{drive_id}",
                    "-O",
                    str(dest),
                ]
            )
        elif kind == "file":
            rel_path = entry.get("path", f"files/{drive_id}")
            dest = output_dir / rel_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            rc = _run([sys.executable, "-m", "gdown", drive_id, "-O", str(dest)])
        else:
            print(f"Unknown sample entry kind: {kind!r}", file=sys.stderr)
            rc = 1
        code = code or rc
    return code


def summarize(output_dir: Path) -> None:
    counts: dict[str, int] = {}
    total = 0
    for path in output_dir.rglob("*"):
        if not path.is_file():
            continue
        total += 1
        ext = path.suffix.lower() or "(no ext)"
        counts[ext] = counts.get(ext, 0) + 1
    print(f"\nSynced files: {total}")
    for ext, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        print(f"  {ext}: {count}")


def main() -> int:
    _load_env()

    default_sample_dir = _env("CORPUS_SAMPLE_DIR", str(ROOT / "PakLAW" / "gdrive-sample"))
    parser = argparse.ArgumentParser(description="Sync Google Drive folder into corpus directory")
    parser.add_argument(
        "output_dir",
        nargs="?",
        default="",
        help="Local corpus directory (default: CORPUS_SAMPLE_DIR or CORPUS_SYNC_DIR from .env)",
    )
    parser.add_argument(
        "--method",
        choices=("rclone", "gdown"),
        default="gdown",
        help="Sync backend for full-folder download",
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Download the small test set defined in GDRIVE_SAMPLE_SOURCES",
    )
    parser.add_argument(
        "--remote",
        default="",
        help="rclone remote path (default: GDRIVE_RCLONE_REMOTE from .env)",
    )
    parser.add_argument(
        "--folder-id",
        default="",
        help="Google Drive folder ID (default: GDRIVE_FOLDER_ID from .env)",
    )
    args = parser.parse_args()

    if args.output_dir:
        output_dir = Path(args.output_dir).resolve()
    elif args.sample:
        output_dir = Path(default_sample_dir).resolve()
    else:
        output_dir = Path(_env("CORPUS_SYNC_DIR", str(ROOT / "PakLAW" / "gdrive-sync"))).resolve()

    folder_id = args.folder_id or _env("GDRIVE_FOLDER_ID")
    remote = args.remote or _env("GDRIVE_RCLONE_REMOTE")

    print(f"Target corpus: {output_dir}")

    if args.sample:
        print("Mode: sample (from GDRIVE_SAMPLE_SOURCES in .env)")
        code = sync_sample(output_dir)
    elif args.method == "rclone":
        code = sync_rclone(remote, output_dir)
    else:
        print("Mode: full folder gdown (from GDRIVE_FOLDER_ID in .env)")
        code = sync_gdown(folder_id, output_dir)

    if code == 0:
        summarize(output_dir)
        print("\nNext step:")
        print(
            "  docker compose --profile ingest run --rm "
            f'-v "{output_dir}:/corpus/PakLAW:ro" ingestion --limit 50'
        )
    else:
        print(
            "\nIf download fails, confirm sharing is 'Anyone with the link' for gdown,\n"
            "or use rclone for private folders. Check GDRIVE_* values in .env.",
            file=sys.stderr,
        )
    return code


if __name__ == "__main__":
    sys.exit(main())
