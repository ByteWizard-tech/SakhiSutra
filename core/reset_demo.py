"""Fresh demo database: python -m core.reset_demo --sqlite PATH

Moves the existing file (and its -wal/-shm) aside as PATH.bak-YYYYmmdd-HHMMSS (nothing is deleted), creates a new
DB with the seed group and prints the join codes. Stop `python -m app` / the bot first: they hold the file open.
"""
import argparse
import os
import sys
from datetime import datetime


def reset(path: str, now: datetime | None = None) -> tuple[str | None, str]:
    """(backup path or None, join codes)."""
    from core import seed
    from core.store import SQLiteStore
    backup = None
    if os.path.exists(path):
        backup = f"{path}.bak-{(now or datetime.now()).strftime('%Y%m%d-%H%M%S')}"
        if os.path.exists(backup):
            raise SystemExit(f"{backup} already exists; try again in a second")
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.replace(path + suffix, backup + suffix)
    s = SQLiteStore(path)
    s.db.close()
    return backup, seed.codes()


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sqlite", required=True, metavar="PATH")
    path = p.parse_args(argv).sqlite
    backup, codes = reset(path)
    print(f"Backed up to {backup}" if backup else "No existing file; nothing backed up.")
    print(f"Fresh demo DB at {path} (seed group g_sakhi_01). Join codes (/join <code>):\n{codes}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
