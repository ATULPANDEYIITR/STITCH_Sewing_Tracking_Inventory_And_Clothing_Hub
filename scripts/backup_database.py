"""Create and verify a consistent SQLite backup using the online backup API."""
from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path


def backup_database(source: str | Path, destination: str | Path) -> Path:
    source_path = Path(source).expanduser().resolve()
    destination_path = Path(destination).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"source database does not exist: {source_path}")
    if source_path == destination_path:
        raise ValueError("backup destination must differ from source")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = destination_path.with_suffix(destination_path.suffix + ".tmp")
    try:
        with (
            sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True) as source_db,
            sqlite3.connect(temporary_path) as backup_db,
        ):
            source_db.backup(backup_db)
            result = backup_db.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise sqlite3.DatabaseError("backup integrity check failed")
        os.replace(temporary_path, destination_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return destination_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="path to the live SQLite database")
    parser.add_argument("destination", help="path for the verified backup")
    args = parser.parse_args()
    target = backup_database(args.source, args.destination)
    print(f"Verified SQLite backup created at {target}")


if __name__ == "__main__":
    main()
