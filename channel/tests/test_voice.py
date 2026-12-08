"""Voice loop and translated replies, with a fake Sarvam (never the network)."""
import time

import core
from channel import bot
from channel.tests.test_bot import LAKSHMI, SAVITHA, FakeTG, join, message, tap
from shared.contract import Button, OutboundMessage

OGG = b"OggS-fake"


class FakeSpeech:
    enabled = True

    def __init__(self, heard="ಇಂದು 10 ಕುರ್ತಾ ಮುಗಿಸಿದೆ", english="I finished 10 kurtas today", keep_numbers=True):
        self.heard, self.english, self.keep = heard, english, keep_numbers
        self.calls = []

    def stt(self, audio, lang):
        self.calls.append(("stt", lang))
        return self.heard

    def translate(self, text, src, tgt):
        self.calls.append(("tr", src, tgt, text))
        if src == tgt:
            return text
        if tgt == "en":
            return self.english
        return f"[{tgt}] {text if self.keep else 'ಮೊತ್ತ'}"

    def tts(self, text, lang):
        self.calls.append(("tts", lang, text))
        return OGG


class VoiceTG(FakeTG):
    def __init__(self):
        super().__init__()
        self.voices, self.downloads = [], []

    def file_bytes(self, file_id):
        self.downloads.append(file_id)
        return OGG

    def send_voice(self, chat, ogg):
        self.voices.append((chat, ogg))

    def action(self, chat, what):
        pass


def voice(user, duration=4, date=None):
    # sent "now" by default: Core's voice confirmation expires, and taps are stamped with the real clock
    return message(user, date=int(time.time()) if date is None else date, voice={"file_id": "v1", "duration": duration})


def test_voice_note_becomes_english_event_with_kannada_original(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "handle_event", lambda ev: seen.append(ev) or [])
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    monkeypatch.setattr(bot, "speech", FakeSpeech())
    bot.handle_update(tg, voice(LAKSHMI))
    [ev] = seen
    assert ev.kind == "voice" and ev.lang == "kn"
    assert ev.original_text == "ಇಂದು 10 ಕುರ್ತಾ ಮುಗಿಸಿದೆ" and ev.text == "I finished 10 kurtas today"
    assert tg.downloads == ["v1"]


def test_unclear_voice_asks_again_without_calling_core(monkeypatch):
    monkeypatch.setattr(core, "handle_event", lambda ev: (_ for _ in ()).throw(AssertionError("called")))
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    monkeypatch.setattr(bot, "speech", FakeSpeech(heard=None))
    bot.handle_update(tg, voice(LAKSHMI))
    assert bot.VOICE_UNCLEAR in tg.to(LAKSHMI)[-1][1]


def test_long_voice_note_is_refused_before_paying_for_it(monkeypatch):
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    fake = FakeSpeech()
    monkeypatch.setattr(bot, "speech", fake)
    bot.handle_update(tg, voice(LAKSHMI, duration=45))
    assert not any(c[0] == "stt" for c in fake.calls) and tg.downloads == []
    assert bot.VOICE_TOO_LONG in tg.to(LAKSHMI)[-1][1]


def test_reply_and_button_labels_translated_values_kept_and_spoken(monkeypatch):
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    monkeypatch.setattr(bot, "speech", FakeSpeech())
    bot.deliver(tg, [OutboundMessage(to_member_id="m_lakshmi", text="Lakshmi, your share is ₹3,600 (40 × ₹90).",
                                     speak=True, buttons=[Button(label="Approve", value="approve_payout:o_1")])])
    chat, text, buttons = tg.sent[-1]
    assert chat == LAKSHMI and text == "[kn] Lakshmi, your share is ₹3,600 (40 × ₹90)."
    assert buttons == [("[kn] Approve", "approve_payout:o_1")]
    assert tg.voices == [(LAKSHMI, OGG)]


def test_translation_that_loses_a_number_adds_english_and_is_not_spoken(monkeypatch):
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    monkeypatch.setattr(bot, "speech", FakeSpeech(keep_numbers=False))
    bot.deliver(tg, [OutboundMessage(to_member_id="m_lakshmi", text="Your share is ₹3,600.", speak=True)])
    text = tg.to(LAKSHMI)[-1][1]
    assert "(English) Your share is ₹3,600." in text
    assert tg.voices == []


def test_typed_kannada_goes_to_core_in_english(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "handle_event", lambda ev: seen.append(ev) or [])
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    monkeypatch.setattr(bot, "speech", FakeSpeech(english="How much have I earned?"))
    bot.handle_update(tg, message(LAKSHMI, "ನಾನು ಎಷ್ಟು ಗಳಿಸಿದ್ದೇನೆ?"))
    [ev] = seen
    assert ev.text == "How much have I earned?" and ev.original_text == "ನಾನು ಎಷ್ಟು ಗಳಿಸಿದ್ದೇನೆ?"


def test_lang_command_switches_reply_language(monkeypatch):
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    fake = FakeSpeech()
    monkeypatch.setattr(bot, "speech", fake)
    bot.handle_update(tg, message(LAKSHMI, "/lang hi"))
    assert core.member_lang("m_lakshmi") == "hi"
    assert tg.to(LAKSHMI)[-1][1].startswith("[hi] ")
    bot.handle_update(tg, message(LAKSHMI, "/lang xx"))
    assert core.member_lang("m_lakshmi") == "hi"


def test_english_member_gets_no_translation_or_voice(monkeypatch):
    tg = VoiceTG()
    join(tg, SAVITHA, "m_savitha")
    fake = FakeSpeech()
    monkeypatch.setattr(bot, "speech", fake)
    core.set_member_lang("m_savitha", "en")
    fake.calls.clear()
    bot.deliver(tg, [OutboundMessage(to_member_id="m_savitha", text="Fair price ₹300", speak=True)])
    assert tg.to(SAVITHA)[-1][1] == "Fair price ₹300" and fake.calls == [] and tg.voices == []


def test_offline_mode_is_unchanged():
    tg = FakeTG()
    join(tg, SAVITHA, "m_savitha")
    bot.handle_update(tg, message(SAVITHA, "500 cotton kurtas, delivery in 20 days"))
    bot.handle_update(tg, tap(SAVITHA, "approve_quote:o_1"))
    assert ("Approve", "approve_split:o_1") in tg.sent[-1][2]
