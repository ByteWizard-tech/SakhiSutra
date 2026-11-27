"""Demo group g_sakhi_01 (illustrative). Capacities sum to 50/day, so 500 pieces split 10 x capacity."""
GROUP = {"group_id": "g_sakhi_01", "name": "Sakhi Sutra SHG", "leader_member_id": "m_savitha",
         "lang": "kn", "reference_photo_url": None}

_CAPS = [("savitha", 6), ("kavya", 6), ("lakshmi", 4), ("meena", 4), ("roopa", 4),
         ("shanthi", 4), ("asha", 4), ("geetha", 4), ("pushpa", 4), ("rekha", 4),
         ("sunitha", 4), ("bhagya", 2)]

MEMBERS = [{"member_id": f"m_{n}", "group_id": "g_sakhi_01", "telegram_user_id": None,
            "name": n.title(), "lang": "kn", "role": "leader" if n == "savitha" else "member",
            "capacity_per_day": c, "skills": ["stitching"], "rate_per_piece": None}
           for n, c in _CAPS]


def to_sql() -> str:
    g = GROUP
    lines = ["-- Generated from core/seed.py; regenerate with: python -m core.seed > db/seed.sql",
             f"insert into groups (group_id, name, leader_member_id, lang) values "
             f"('{g['group_id']}', '{g['name']}', '{g['leader_member_id']}', '{g['lang']}');",
             "insert into members (member_id, group_id, name, lang, role, capacity_per_day, skills) values"]
    vals = [f"  ('{m['member_id']}', '{m['group_id']}', '{m['name']}', '{m['lang']}', "
            f"'{m['role']}', {m['capacity_per_day']}, '{{stitching}}')" for m in MEMBERS]
    return "\n".join(lines) + "\n" + ",\n".join(vals) + ";\n"


if __name__ == "__main__":
    print(to_sql(), end="")
