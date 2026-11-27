"""Storage behind one interface. Only this module may import supabase."""
from typing import Protocol

from core import seed

TABLES = ("groups", "members", "orders", "assignments", "progress",
          "quality_flags", "reallocations")
KEYS = {"groups": "group_id", "members": "member_id", "orders": "order_id",
        "assignments": "assignment_id", "progress": "progress_id",
        "quality_flags": "flag_id", "reallocations": "realloc_id"}


class Store(Protocol):
    ledger: list[dict]
    def get(self, table: str, key: str) -> dict | None: ...
    def put(self, table: str, row: dict) -> dict: ...
    def find(self, table: str, **where) -> list[dict]: ...
    def next_id(self, name: str) -> int: ...


class MemoryStore:
    def __init__(self, with_seed: bool = True):
        self.tables: dict[str, dict[str, dict]] = {t: {} for t in TABLES}
        self.ledger: list[dict] = []
        self.counters: dict[str, int] = {}
        if with_seed:
            self.put("groups", dict(seed.GROUP))
            for m in seed.MEMBERS:
                self.put("members", dict(m))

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


def make_store() -> Store:
    from core import config
    if config.STORE == "memory":
        return MemoryStore()
    raise NotImplementedError("SupabaseStore lands in IMPLEMENTATION_PLAN step 3.6")
