import core
from channel import bot, sarvam
from channel.tests.test_bot import CODE, FakeTG, LAKSHMI, SAVITHA, join, message


def test_switch_is_off_by_default():
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    bot.handle_update(tg, message(SAVITHA, "/switch lakshmi"))
    assert tg.sent[-1][1] == "Switching is not available."
    assert core.member_for_telegram(SAVITHA)[0] == "m_savitha"


def test_switch_relinks_one_phone_by_name_and_code(monkeypatch):
    monkeypatch.setenv("CHANNEL_TEST_SWITCH", "1")
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    bot.handle_update(tg, message(SAVITHA, "/switch Lakshmi"))
    assert core.member_for_telegram(SAVITHA)[0] == "m_lakshmi"
    assert "now Lakshmi" in tg.sent[-1][1] and tg.sent[-1][0] == SAVITHA
    assert core.telegram_for_member("m_savitha") is None  # her code is free again
    bot.handle_update(tg, message(SAVITHA, f"/switch {CODE['m_savitha']}"))
    assert core.member_for_telegram(SAVITHA)[0] == "m_savitha"


def test_switch_steals_the_member_from_another_phone_and_lists_members(monkeypatch):
    monkeypatch.setenv("CHANNEL_TEST_SWITCH", "1")
    tg = FakeTG()
    join(tg, LAKSHMI, "m_lakshmi")
    bot.handle_update(tg, message(SAVITHA, "/switch lakshmi"))  # Savitha's phone was never registered
    assert core.member_for_telegram(SAVITHA)[0] == "m_lakshmi" and core.member_for_telegram(LAKSHMI) is None
    bot.handle_update(tg, message(SAVITHA, "/switch"))
    assert "Lakshmi (member)" in tg.sent[-1][1] and "Savitha (leader)" in tg.sent[-1][1]
    bot.handle_update(tg, message(SAVITHA, "/switch nobody"))
    assert "No such member" in tg.sent[-1][1]


def test_translation_that_invents_money_or_drops_kurta_is_rejected():
    en = "You said 10 cotton kurtas finished, right?"
    assert not sarvam.faithful(en, "ನೀವು 10 rupees ಮುಗಿತು ಅಂತ ಹೇಳಿದ್ರಿ, correct ಅಲ್ವಾ?")
    assert not sarvam.faithful(en, "ನೀವು 10 ಮುಗಿತು ಅಂತ ಹೇಳಿದ್ರಿ")
    assert sarvam.faithful(en, "ನೀವು 10 cotton kurtas finish ಮಾಡಿದ್ದೀರಿ ಅಂತ ಹೇಳಿದ್ರಿ, correct ಅಲ್ವಾ?")
    assert sarvam.faithful("Fair price ₹300", "ನ್ಯಾಯಯುತ ಬೆಲೆ ₹300")  # real money stays allowed


def test_switch_delivers_messages_held_while_she_was_not_linked(monkeypatch):
    from shared.contract import OutboundMessage
    monkeypatch.setenv("CHANNEL_TEST_SWITCH", "1")
    monkeypatch.setattr(bot, "held", {})
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    bot.handle_update(tg, message(SAVITHA, "/switch lakshmi"))
    bot.deliver(tg, [OutboundMessage(to_member_id="m_savitha", text="Move 11 cotton kurtas to Kavya?")])
    assert "Move 11" not in tg.sent[-1][1]
    bot.handle_update(tg, message(SAVITHA, "/switch savitha"))
    assert "now Savitha" in tg.sent[-2][1] and tg.sent[-1][:2] == (SAVITHA, "Move 11 cotton kurtas to Kavya?")
    assert bot.held == {}


def test_nothing_is_held_without_test_switch(monkeypatch):
    from shared.contract import OutboundMessage
    monkeypatch.setattr(bot, "held", {})
    bot.deliver(FakeTG(), [OutboundMessage(to_member_id="m_savitha", text="hi")])
    assert bot.held == {}
