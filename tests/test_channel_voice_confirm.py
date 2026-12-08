"""End to end through the channel test harness: voice number -> Yes/No question -> Yes -> progress saved."""
from channel import bot
from channel.tests.test_bot import LAKSHMI, SAVITHA, join, message, tap
from channel.tests.test_voice import FakeSpeech, VoiceTG, voice
import pytest

from core import orchestrator


@pytest.fixture(autouse=True)
def fresh_store():
    orchestrator._default_store = None
    yield
    orchestrator._default_store = None


def test_voice_number_needs_yes_through_the_bot(monkeypatch):
    tg = VoiceTG()
    join(tg, SAVITHA, "m_savitha")
    join(tg, LAKSHMI, "m_lakshmi")
    bot.handle_update(tg, message(SAVITHA, "500 cotton kurtas, delivery in 20 days"))
    bot.handle_update(tg, tap(SAVITHA, "approve_quote:o_1"))
    bot.handle_update(tg, tap(SAVITHA, "approve_split:o_1"))
    monkeypatch.setattr(bot, "speech", FakeSpeech())
    store = orchestrator.default_store()
    before = len(store.find("progress"))

    bot.handle_update(tg, voice(LAKSHMI))
    chat, text, buttons = tg.sent[-1]
    assert chat == LAKSHMI and "10" in text and "right?" in text
    data = [v for _, v in buttons]
    assert [d.split(":")[0] for d in data] == ["confirm_voice", "reject_voice"]
    assert all(len(d.encode()) <= 64 for d in data)  # Telegram callback_data limit
    assert len(store.find("progress")) == before and tg.voices  # nothing saved yet; question spoken

    bot.handle_update(tg, tap(LAKSHMI, data[0]))
    assert len(store.find("progress")) == before + 1
    assert "10" in tg.to(LAKSHMI)[-1][1]  # her reply; the leader may also get a "behind" note, depending on today's date
