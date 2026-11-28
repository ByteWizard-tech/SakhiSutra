import json
from pathlib import Path

import core
from channel import bot
from core.seed import MEMBERS
from shared.contract import InboundEvent

CODE = {m["member_id"]: m["join_code"] for m in MEMBERS}
NAMES = [m["name"] for m in MEMBERS]
SAVITHA, LAKSHMI, REKHA = 1001, 1003, 1010  # fake Telegram user ids
DATE = 1796272200  # 2026-12-03 10:00 IST


class FakeTG:
    def __init__(self):
        self.sent, self.answered = [], []

    def send(self, chat, text, buttons=()):
        self.sent.append((chat, text, list(buttons)))
        return {"message_id": len(self.sent)}

    def answer(self, callback_id):
        self.answered.append(callback_id)

    def to(self, chat):
        return [s for s in self.sent if s[0] == chat]


def message(user, text=None, date=DATE, **extra):
    return {"update_id": 1, "message": {"message_id": 1, "from": {"id": user}, "chat": {"id": user}, "date": date,
                                        **({"text": text} if text is not None else {}), **extra}}


def tap(user, data):
    return {"update_id": 2, "callback_query": {"id": "cb1", "from": {"id": user}, "data": data}}


def join(tg, user, member_id):
    bot.handle_update(tg, message(user, f"/join {CODE[member_id]}"))


def test_unregistered_user_is_asked_to_join_and_core_is_not_called(monkeypatch):
    monkeypatch.setattr(core, "handle_event", lambda ev: (_ for _ in ()).throw(AssertionError("called")))
    tg = FakeTG()
    bot.handle_update(tg, message(555, "500 cotton kurtas, delivery in 20 days"))
    assert tg.sent == [(555, bot.JOIN_HELP, [])]


def test_join_wrong_code_replies_to_same_chat():
    tg = FakeTG()
    bot.handle_update(tg, message(555, "/join 0000"))
    [(chat, text, _)] = tg.sent
    assert chat == 555 and "not right" in text


def test_join_then_order_gets_quote_with_buttons():
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    assert "Welcome Savitha" in tg.sent[-1][1]
    bot.handle_update(tg, message(SAVITHA, "500 cotton kurtas, delivery in 20 days"))
    chat, text, buttons = tg.sent[-1]
    assert chat == SAVITHA and "₹300" in text and "₹1,50,000" in text
    assert buttons == [("Approve", "approve_quote:o_1"), ("Change", "change_quote:o_1")]


def test_button_tap_is_answered_and_routed():
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    bot.handle_update(tg, message(SAVITHA, "500 cotton kurtas, delivery in 20 days"))
    bot.handle_update(tg, tap(SAVITHA, "approve_quote:o_1"))
    assert tg.answered == ["cb1"]
    assert ("Approve", "approve_split:o_1") in tg.sent[-1][2]  # split proposal follows


def test_approved_split_reaches_linked_member_and_skips_unlinked():
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    join(tg, LAKSHMI, "m_lakshmi")
    bot.handle_update(tg, message(SAVITHA, "500 cotton kurtas, delivery in 20 days"))
    bot.handle_update(tg, tap(SAVITHA, "approve_quote:o_1"))
    bot.handle_update(tg, tap(SAVITHA, "approve_split:o_1"))
    assert any(t.startswith("Lakshmi, 40") for _, t, _ in tg.to(LAKSHMI))
    assert {c for c, _, _ in tg.sent} == {SAVITHA, LAKSHMI}  # 10 unlinked members logged, not sent


def test_event_carries_member_lang_and_offset_aware_message_time(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "handle_event", lambda ev: seen.append(ev) or [])
    tg = FakeTG()
    join(tg, LAKSHMI, "m_lakshmi")
    bot.handle_update(tg, message(LAKSHMI, "I finished 10 kurtas"))
    [ev] = seen
    assert ev.kind == "text" and ev.lang == "kn" and ev.member_id == "m_lakshmi"
    assert ev.ts.isoformat() == "2026-12-03T10:00:00+05:30"


def test_voice_asks_to_type_until_bhashini(monkeypatch):
    monkeypatch.setattr(core, "handle_event", lambda ev: (_ for _ in ()).throw(AssertionError("called")))
    tg = FakeTG()
    join(tg, LAKSHMI, "m_lakshmi")
    bot.handle_update(tg, message(LAKSHMI, voice={"file_id": "x", "duration": 3}))
    assert tg.sent[-1] == (LAKSHMI, bot.VOICE_LATER, [])


def test_photo_without_upload_becomes_leader_review():
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    join(tg, LAKSHMI, "m_lakshmi")
    for u in (message(SAVITHA, "500 cotton kurtas, delivery in 20 days"), tap(SAVITHA, "approve_quote:o_1"),
              tap(SAVITHA, "approve_split:o_1"), message(LAKSHMI, caption="my kurta", photo=[{"file_id": "p"}])):
        bot.handle_update(tg, u)
    assert "group will look" in tg.to(LAKSHMI)[-1][1]
    assert ("Approve", "approve_photo:f_1") in tg.to(SAVITHA)[-1][2]


def test_demo_replay_delivers_only_to_linked_phones_and_keeps_privacy():
    """The finale arc through deliver(): 3 real phones, the other 9 members replayed."""
    tg = FakeTG()
    for user, mid in ((SAVITHA, "m_savitha"), (LAKSHMI, "m_lakshmi"), (REKHA, "m_rekha")):
        join(tg, user, mid)
    for raw in json.loads(Path("demo/demo_order.json").read_text(encoding="utf-8")):
        bot.deliver(tg, core.handle_event(InboundEvent(**raw)))
    assert {c for c, _, _ in tg.sent} <= {SAVITHA, LAKSHMI, REKHA}
    assert all(len(v.encode()) <= 64 for _, _, b in tg.sent for _, v in b)  # Telegram callback_data limit
    lakshmi_text = " ".join(t for _, t, _ in tg.to(LAKSHMI))
    assert "₹3,600" in lakshmi_text
    assert not [n for n in NAMES if n != "Lakshmi" and n in lakshmi_text]  # never another member's record


def test_daily_check_runs_once_a_day_from_nine(monkeypatch):
    from datetime import datetime
    calls = []
    monkeypatch.setattr(core, "run_daily_check", lambda gid, on: calls.append((gid, on.isoformat())) or [])
    at = lambda d, h: datetime(2026, 12, d, h, 5, tzinfo=bot.IST)
    last = bot.daily_check(FakeTG(), at(9, 8), None)        # before 09:00: nothing
    last = bot.daily_check(FakeTG(), at(9, 9), last)        # 09:05: runs
    last = bot.daily_check(FakeTG(), at(9, 17), last)       # same day: not again
    bot.daily_check(FakeTG(), at(10, 9), last)              # next day: runs
    assert calls == [("g_sakhi_01", "2026-12-09"), ("g_sakhi_01", "2026-12-10")]


def test_daily_check_warns_leader_about_silent_members():
    from datetime import datetime
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    for u in (message(SAVITHA, "500 cotton kurtas, delivery in 20 days"), tap(SAVITHA, "approve_quote:o_1"),
              tap(SAVITHA, "approve_split:o_1")):
        bot.handle_update(tg, u)
    before = len(tg.sent)
    bot.daily_check(tg, datetime(2026, 12, 9, 9, 0, tzinfo=bot.IST), None)  # 6 of 12 days in, nobody reported
    new = tg.sent[before:]
    assert new and all(c == SAVITHA for c, _, _ in new)
    assert any("behind" in t for _, t, _ in new)
