"""Create a verified backup of the scheduler database before a migration.

Usage:
    python -B tools/backup_and_verify.py [--source PATH] [--dest PATH]

The backup is written with ``sqlite3.Connection.backup()`` (a consistent
page-level copy taken while the connection holds a read lock), then verified:

* ``PRAGMA integrity_check`` must report ``ok``
* ``PRAGMA foreign_key_check`` must return no rows
* the table list must match the source
* every table row count must match the source
* a deterministic content checksum per table must match the source

Exit code 0 means the backup is byte-faithful in content and safe to keep.
Exit code 1 means the backup must not be used and the migration must not run.
"""

from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_SOURCE = Path("instance/project_scheduler.sqlite")
BACKUP_DIR = Path("instance")


def table_names(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def columns_of(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def table_checksum(connection: sqlite3.Connection, table: str) -> str:
    """Hash rows in primary-key order so the digest is deterministic."""
    columns = columns_of(connection, table)
    select = ", ".join(f'"{column}"' for column in columns)
    digest = hashlib.sha256()
    for row in connection.execute(f'SELECT {select} FROM "{table}" ORDER BY rowid'):
        digest.update(repr(tuple(row)).encode("utf-8"))
        digest.update(b"\x1e")
    return digest.hexdigest()


def describe(connection: sqlite3.Connection) -> dict:
    info = {"tables": {}, "integrity": None, "foreign_key_violations": None}
    info["integrity"] = connection.execute("PRAGMA integrity_check").fetchone()[0]
    info["foreign_key_violations"] = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()
    for table in table_names(connection):
        count = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        info["tables"][table] = {
            "count": count,
            "checksum": table_checksum(connection, table),
        }
    return info


def compare(source: dict, backup: dict) -> list[str]:
    problems: list[str] = []
    if backup["integrity"] != "ok":
        problems.append(f"backup integrity_check = {backup['integrity']!r}")
    if source["integrity"] != "ok":
        problems.append(f"source integrity_check = {source['integrity']!r}")
    if backup["foreign_key_violations"]:
        problems.append(
            f"backup foreign_key_check returned {len(backup['foreign_key_violations'])} row(s)"
        )
    if set(source["tables"]) != set(backup["tables"]):
        problems.append(
            "table list differs: "
            f"source={sorted(source['tables'])} backup={sorted(backup['tables'])}"
        )
    for table in sorted(set(source["tables"]) & set(backup["tables"])):
        left = source["tables"][table]
        right = backup["tables"][table]
        if left["count"] != right["count"]:
            problems.append(
                f"{table}: row count {left['count']} != {right['count']}"
            )
        if left["checksum"] != right["checksum"]:
            problems.append(f"{table}: content checksum differs")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--dest", default=None)
    args = parser.parse_args(argv)

    source_path = Path(args.source)
    if not source_path.exists():
        print(f"FAIL source database not found: {source_path}")
        return 1

    if args.dest:
        dest_path = Path(args.dest)
    else:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest_path = BACKUP_DIR / f"project_scheduler.backup-snapshot-{stamp}.sqlite"
    if dest_path.exists():
        print(f"FAIL destination already exists, refusing to overwrite: {dest_path}")
        return 1
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    source_connection = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    try:
        source_info = describe(source_connection)
        backup_connection = sqlite3.connect(dest_path)
        try:
            source_connection.backup(backup_connection)
            backup_connection.commit()
        finally:
            backup_connection.close()
    finally:
        source_connection.close()

    check_connection = sqlite3.connect(f"file:{dest_path}?mode=ro", uri=True)
    try:
        backup_info = describe(check_connection)
    finally:
        check_connection.close()

    problems = compare(source_info, backup_info)

    print(f"source      : {source_path}")
    print(f"backup      : {dest_path}")
    print(f"size        : {dest_path.stat().st_size} bytes")
    print(f"integrity   : {backup_info['integrity']}")
    print(f"fk_violation: {len(backup_info['foreign_key_violations'])}")
    print("tables:")
    for table in sorted(backup_info["tables"]):
        entry = backup_info["tables"][table]
        print(
            f"  {table:<32} rows={entry['count']:<6} "
            f"sha256={entry['checksum'][:16]}…"
        )

    if problems:
        print("RESULT: FAIL")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print("RESULT: PASS — backup matches source (tables, row counts, checksums)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
