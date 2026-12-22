"""Report rows that break a foreign key. Read-only: never changes the database.

SQLite did not enforce foreign keys before 18 Dec 2026, so older data can hold
rows pointing at deleted parents (e.g. a request whose patient was deleted).
Prints counts per table only, never row contents.

Run from the repo root:
    python -m scripts.check_foreign_keys            # checks ./sarah.db
    python -m scripts.check_foreign_keys path/to.db
"""
import os
import sqlite3
import sys
from collections import Counter


def check(path: str) -> int:
    """0 = clean, 1 = problems found, 2 = file missing."""
    if not os.path.exists(path):
        print(f"{path} not found.")
        return 2

    # mode=ro: SQLite refuses every write and never creates the file.
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        con.close()

    if not rows:
        print("No foreign key problems found.")
        return 0

    counts = Counter((table, parent) for table, _rowid, parent, _fk in rows)
    print("Rows pointing at a missing parent row:")
    for (table, parent), n in sorted(counts.items()):
        print(f"  {table} -> {parent}: {n}")
    print("These rows still work but cannot be changed in a way that touches that link.")
    return 1


if __name__ == "__main__":
    sys.exit(check(sys.argv[1] if len(sys.argv) > 1 else "sarah.db"))
