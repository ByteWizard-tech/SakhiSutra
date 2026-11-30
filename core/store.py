"""Storage behind one interface. Only this module may import supabase.

STORE=sqlite (default, file at SQLITE_PATH) | memory (tests) | supabase (SUPABASE_URL + SUPABASE_SERVICE_KEY).
"""
import contextlib
import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Protocol

from core import seed

TABLES = ("groups", "members", "orders", "assignments", "progress",
          "quality_flags", "reallocations", "voice_pending")
KEYS = {"groups": "group_id", "members": "member_id", "orders": "order_id",
        "assignments": "assignment_id", "progress": "progress_id",
        "quality_flags": "flag_id", "reallocations": "realloc_id",
        "voice_pending": "pending_id"}
SQLITE_SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema_sqlite.sql"


class Store(Protocol):
    def get(self, table: str, key: str) -> dict | None: ...
    def put(self, table: str, row: dict) -> dict: ...
    def find(self, table: str, **where) -> list[dict]: ...
    def next_id(self, name: str) -> int: ...
    def ledger_rows(self) -> list[dict]: ...
    def ledger_last(self) -> dict | None: ...
    def ledger_append(self, row: dict) -> None: ...
    def transaction(self): ...  # context manager; rolls back on error where the backend can


def load_seed(store) -> None:
    store.put("groups", dict(seed.GROUP))
    for m in seed.MEMBERS:
        store.put("members", dict(m))


class MemoryStore:
    def __init__(self, with_seed: bool = True):
        self.tables: dict[str, dict[str, dict]] = {t: {} for t in TABLES}
        self.ledger: list[dict] = []
        self.counters: dict[str, int] = {}
        if with_seed:
            load_seed(self)

    def get(self, table, key):
        row = self.tables[table].get(key)
        return dict(row) if row else None

    def put(self, table, row):
        self.tables[table][row[KEYS[table]]] = dict(row)
        return row

    def find(self, table, **where):
        return [dict(r) for r in self.tables[table].values()
                if all(r.get(k) == v for k, v in where.items())]

    def next_id(self, name):
        self.counters[name] = self.counters.get(name, 0) + 1
        return self.counters[name]

    def ledger_rows(self):
        return self.ledger  # shortcut: the live list, so tests can tamper with it

    def ledger_last(self):
        return self.ledger[-1] if self.ledger else None

    def ledger_append(self, row):
        self.ledger.append(row)

    def transaction(self):
        return contextlib.nullcontext()  # no rollback in memory


class SQLiteStore:
    """stdlib sqlite3. Creates the schema if missing and loads the seed into an empty database."""

    def __init__(self, path: str, with_seed: bool = True):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()  # one connection shared across threads (API threadpool)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma foreign_keys = on")
        self.db.execute("pragma journal_mode = wal")  # bot and dashboard API can share the file
        self.db.executescript(SQLITE_SCHEMA.read_text())
        self._types = {t: {r["name"]: r["type"].upper() for r in self.db.execute(f"pragma table_info({t})")}
                       for t in (*TABLES, "ledger")}
        if with_seed and not self.db.execute("select 1 from groups limit 1").fetchone():
            with self.transaction():
                load_seed(self)

    def _enc(self, table, row):
        types = self._types[table]
        unknown = set(row) - set(types)
        if unknown:
            raise KeyError(f"{table} has no columns {sorted(unknown)}")
        return {k: (json.dumps(v, ensure_ascii=False) if types[k] == "JSON" and v is not None
                    else int(v) if types[k] == "BOOLEAN" and v is not None else v) for k, v in row.items()}

    def _dec(self, table, r):
        if r is None:
            return None
        types = self._types[table]
        return {k: (json.loads(r[k]) if types[k] == "JSON" and r[k] is not None
                    else bool(r[k]) if types[k] == "BOOLEAN" and r[k] is not None else r[k]) for k in r.keys()}

    def get(self, table, key):
        with self._lock:
            return self._dec(table, self.db.execute(f"select * from {table} where {KEYS[table]} = ?", (key,)).fetchone())

    def put(self, table, row):
        r = self._enc(table, row)
        cols = ", ".join(r)
        updates = ", ".join(f"{c} = excluded.{c}" for c in r if c != KEYS[table]) or f"{KEYS[table]} = excluded.{KEYS[table]}"
        with self._lock:
            self.db.execute(f"insert into {table} ({cols}) values ({', '.join('?' * len(r))}) "
                            f"on conflict({KEYS[table]}) do update set {updates}", tuple(r.values()))
        return row

    def find(self, table, **where):
        enc = self._enc(table, where)
        sql = f"select * from {table}" + (" where " + " and ".join(f"{k} is ?" for k in enc) if enc else "") + " order by rowid"
        with self._lock:
            return [self._dec(table, r) for r in self.db.execute(sql, tuple(enc.values()))]

    def next_id(self, name):
        with self._lock:
            return self.db.execute("insert into counters (name, value) values (?, 1) on conflict(name) "
                                   "do update set value = value + 1 returning value", (name,)).fetchone()[0]

    def ledger_rows(self):
        with self._lock:
            return [self._dec("ledger", r) for r in self.db.execute("select * from ledger order by seq")]

    def ledger_last(self):
        with self._lock:
            return self._dec("ledger", self.db.execute("select * from ledger order by seq desc limit 1").fetchone())

    def ledger_append(self, row):
        r = self._enc("ledger", row)
        with self._lock:
            self.db.execute(f"insert into ledger ({', '.join(r)}) values ({', '.join('?' * len(r))})", tuple(r.values()))

    @contextlib.contextmanager
    def transaction(self):
        with self._lock:
            if self.db.in_transaction:  # nested: the outer transaction owns commit/rollback
                yield
                return
            self.db.execute("begin immediate")
            try:
                yield
            except BaseException:
                self.db.execute("rollback")
                raise
            self.db.execute("commit")


class SupabaseStore:
    """supabase-py over PostgREST. Run db/schema.sql in the Supabase SQL editor first.
    No multi-statement transactions over REST: transaction() does not roll back."""

    def __init__(self, url: str, key: str):
        from supabase import create_client
        self.c = create_client(url, key)

    def get(self, table, key):
        data = self.c.table(table).select("*").eq(KEYS[table], key).limit(1).execute().data
        return data[0] if data else None

    def put(self, table, row):
        self.c.table(table).upsert(row).execute()
        return row

    def find(self, table, **where):
        q = self.c.table(table).select("*")
        for k, v in where.items():
            q = q.is_(k, "null") if v is None else q.eq(k, v)
        return q.order(KEYS[table]).execute().data

    def next_id(self, name):
        return int(self.c.rpc("next_id", {"counter": name}).execute().data)

    def ledger_rows(self):
        return self.c.table("ledger").select("*").order("seq").execute().data

    def ledger_last(self):
        data = self.c.table("ledger").select("*").order("seq", desc=True).limit(1).execute().data
        return data[0] if data else None

    def ledger_append(self, row):
        self.c.table("ledger").insert(row).execute()

    def transaction(self):
        return contextlib.nullcontext()


def make_store() -> Store:
    from core import config
    if config.STORE == "memory":
        return MemoryStore()
    if config.STORE == "sqlite":
        return SQLiteStore(config.SQLITE_PATH)
    if config.STORE == "supabase":
        if not (config.SUPABASE_URL and config.SUPABASE_SERVICE_KEY):
            raise RuntimeError("STORE=supabase needs SUPABASE_URL and SUPABASE_SERVICE_KEY")
        return SupabaseStore(config.SUPABASE_URL, config.SUPABASE_SERVICE_KEY)
    raise ValueError(f"unknown STORE={config.STORE!r}; use sqlite, memory or supabase")
