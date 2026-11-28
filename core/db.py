"""Create tables and load the seed for the configured STORE.

    python -m core.db init            # STORE=sqlite (default): creates SQLITE_PATH
    python -m core.db init --reset    # SQLite only: delete the file first
"""
import argparse
import os
import sys

from core import config
from core.store import SQLiteStore, load_seed, make_store


def init(reset: bool = False) -> str:
    if config.STORE == "memory":
        return "STORE=memory: nothing to create (each process starts from the seed)."
    if config.STORE == "sqlite":
        if reset:
            for suffix in ("", "-wal", "-shm"):
                if os.path.exists(config.SQLITE_PATH + suffix):
                    os.remove(config.SQLITE_PATH + suffix)
        s = SQLiteStore(config.SQLITE_PATH)
        return f"SQLite ready at {config.SQLITE_PATH}: {len(s.find('members'))} members, {len(s.find('orders'))} orders."
    if config.STORE == "supabase":
        s = make_store()
        load_seed(s)  # upsert: safe to re-run
        return ("Supabase seed loaded. Tables are not created over the API: run db/schema.sql "
                "in the Supabase SQL editor first.")
    raise SystemExit(f"unknown STORE={config.STORE!r}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252; we print ₹ and →
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["init"])
    p.add_argument("--reset", action="store_true")
    print(init(p.parse_args().reset))


if __name__ == "__main__":
    sys.exit(main())
