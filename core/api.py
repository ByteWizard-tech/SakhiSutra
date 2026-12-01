"""Read-only dashboard API (GET only), leader-only: every endpoint needs `Authorization: Bearer $DASHBOARD_TOKEN`.

There is deliberately no member endpoint: members hear their own record through the bot ("My account").
Paths PROPOSED in docs/BACKEND_STRUCTURE.md; agree with Nithin.
"""
import hmac
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core import config, orchestrator as orch
from core.agents import pay, track
from core.agents.common import ACTIVE, dates, rejected, reported
from core.ledger import verify_chain
from core.store import Store

_bearer = HTTPBearer(auto_error=False)


def require_leader(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    """Fail closed: no DASHBOARD_TOKEN configured means nobody gets in."""
    token = config.DASHBOARD_TOKEN
    if not token or not cred or not hmac.compare_digest(cred.credentials.encode(), token.encode()):
        raise HTTPException(401, "missing or invalid bearer token", headers={"WWW-Authenticate": "Bearer"})


app = FastAPI(title="SakhiSutra Core (read-only)")
app.add_middleware(CORSMiddleware, allow_origins=config.DASHBOARD_ORIGINS, allow_methods=["GET"],
                   allow_headers=["Authorization"])
leader = APIRouter(dependencies=[Depends(require_leader)])  # every /api route; only /healthz is open


def get_store() -> Store:
    return orch.default_store()


def _order(store, order_id):
    o = store.get("orders", order_id)
    if not o:
        raise HTTPException(404, "order not found")
    return o


@leader.get("/api/groups/{group_id}/orders")
def orders(group_id: str, store: Store = Depends(get_store)):
    rows = store.ledger_rows()
    return [{**{k: o[k] for k in ("order_id", "product", "quantity", "deadline", "status",
                                  "quoted_price_per_piece", "delivered_at")},
             **pay.fund_totals(rows, o["order_id"])}
            for o in store.find("orders", group_id=group_id)]


@leader.get("/api/orders/{order_id}/progress")
def progress(order_id: str, as_of: date | None = None, store: Store = Depends(get_store)):
    """`behind` is judged on the order's own calendar: as_of (default today, IST) clamped to [start, due]."""
    o = _order(store, order_id)
    due, days = dates(o)
    start = date.fromisoformat(o["created_at"][:10])
    on = min(max(as_of or datetime.now(ZoneInfo("Asia/Kolkata")).date(), start), due)
    elapsed = (on - start).days
    rows = []
    for a in store.find("assignments", order_id=order_id):
        rep = reported(store, order_id, a["member_id"])
        rows.append({"member_id": a["member_id"], "name": store.get("members", a["member_id"])["name"],
                     "assigned": a["pieces"], "reported": rep,
                     "accepted": pay.accepted(a["pieces"], rep, rejected(store, order_id, a["member_id"])),
                     "due_date": a["due_date"], "as_of": on.isoformat(),
                     "expected": track.expected(a["pieces"], elapsed, days),
                     "behind": o["status"] in ACTIVE and track.is_behind(rep, a["pieces"], elapsed, days)})
    return rows


@leader.get("/api/orders/{order_id}/flags")
def flags(order_id: str, store: Store = Depends(get_store)):
    _order(store, order_id)
    return store.find("quality_flags", order_id=order_id)


@leader.get("/api/groups/{group_id}/ledger")
def ledger(group_id: str, store: Store = Depends(get_store)):
    ok, bad = verify_chain(rows := store.ledger_rows())  # chain spans all groups; verify whole chain, then filter
    return {"rows": [r for r in rows if r["group_id"] == group_id],
            "chain_verified": ok, "first_bad_seq": bad}


app.include_router(leader)


@app.get("/healthz")
def healthz(store: Store = Depends(get_store)):
    """No auth, for the host's health probe. Says nothing about members or money."""
    return {"ok": True, "chain_verified": verify_chain(store.ledger_rows())[0], "store": type(store).__name__}
