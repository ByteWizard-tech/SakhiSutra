"""Demo group g_sakhi_01 (illustrative). Capacities sum to 50/day, so 500 pieces split 10 x capacity.

    python -m core.seed            # print db/seed.sql
    python -m core.seed --codes    # print each member's 4-digit join code (for Channel's /join)
"""
import sys

from core import config
from core.photos import photo_url_ok


def _reference_url() -> str | None:
    """REFERENCE_PHOTO_URL (e.g. a Supabase Storage public URL) if it is https and not a Telegram file URL."""
    url = config.REFERENCE_PHOTO_URL
    if url and not photo_url_ok(url):
        import logging
        logging.getLogger("sakhisutra.seed").warning("REFERENCE_PHOTO_URL ignored: must be https and not api.telegram.org")
        return None
    return url or None

GROUP = {"group_id": "g_sakhi_01", "name": "Sakhi Sutra SHG", "leader_member_id": "m_savitha",
         "lang": "kn", "reference_photo_url": _reference_url()}

# shortcut: demo join codes are fixed and public in the repo; generate random ones per real group
_CAPS = [("savitha", 6, "4821"), ("kavya", 6, "3907"), ("lakshmi", 4, "5163"), ("meena", 4, "2748"),
         ("roopa", 4, "6290"), ("shanthi", 4, "1835"), ("asha", 4, "7412"), ("geetha", 4, "9056"),
         ("pushpa", 4, "3374"), ("rekha", 4, "8629"), ("sunitha", 4, "4597"), ("bhagya", 2, "6018")]

MEMBERS = [{"member_id": f"m_{n}", "group_id": "g_sakhi_01", "telegram_user_id": None,
            "name": n.title(), "lang": "kn", "role": "leader" if n == "savitha" else "member",
            "capacity_per_day": c, "skills": ["stitching"], "rate_per_piece": None, "join_code": code}
           for n, c, code in _CAPS]


def to_sql() -> str:
    g = GROUP
    lines = ["-- Generated from core/seed.py; regenerate with: python -m core.seed > db/seed.sql",
             f"insert into groups (group_id, name, leader_member_id, lang) values "
             f"('{g['group_id']}', '{g['name']}', '{g['leader_member_id']}', '{g['lang']}');",
             "insert into members (member_id, group_id, name, lang, role, capacity_per_day, skills, join_code) values"]
    vals = [f"  ('{m['member_id']}', '{m['group_id']}', '{m['name']}', '{m['lang']}', "
            f"'{m['role']}', {m['capacity_per_day']}, '{{stitching}}', '{m['join_code']}')" for m in MEMBERS]
    return "\n".join(lines) + "\n" + ",\n".join(vals) + ";\n"


def codes() -> str:
    return "\n".join(f"{m['join_code']}  {m['member_id']:<12} {m['name']}" for m in MEMBERS)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252; we print ₹ and →
    print(codes() if "--codes" in sys.argv else to_sql(), end="\n" if "--codes" in sys.argv else "")
