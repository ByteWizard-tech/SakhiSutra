from channel import bot
from channel.spoken import spoken_version
from channel.tests.test_bot import LAKSHMI, join
from channel.tests.test_voice import FakeSpeech, VoiceTG
from shared.contract import Button, OutboundMessage

QUOTE = ("Fair price ₹300 per piece: material ₹160 + labour 1.5 h × ₹60 = ₹90 + overheads ₹15 + group margin ₹35. "
         "Minimum (no margin) ₹265. Quote for 500 cotton kurtas: ₹1,50,000. A guess of ₹210 would lose ₹45,000. "
         "(Sample costs, illustrative.)")
SPLIT = ("Proposed split of 500 cotton kurtas, due 20 Dec. Split by each member's daily capacity over 12 working days.\n"
         "Savitha: 60\nKavya: 60\nLakshmi: 40 (set by leader)")
SHARE = "Lakshmi, your share is ₹3,600 (40 × ₹90). Do you approve the group payout?"
LEADER_PAY = ("All 500 cotton kurtas delivered. Proposed payout: accepted pieces × ₹90 labour each. Total ₹45,000. "
              "Needs the leader's approval plus 6 member approvals (more than half of the 12).\nLakshmi: 40 × ₹90 = ₹3,600")


def test_quote_drops_the_breakdown_and_keeps_the_numbers_that_matter():
    out = spoken_version(QUOTE, ["approve_quote:o_1", "change_quote:o_1"])
    assert out == ("The fair price is ₹300 per piece. The quote for 500 cotton kurtas is ₹1,50,000. "
                   "A guess of ₹210 would lose ₹45,000. Please approve it, or change it.")
    assert "×" not in out and "=" not in out and "+" not in out and "(" not in out and "labour" not in out


def test_split_reads_each_members_share_but_not_the_capacity_explanation():
    out = spoken_version(SPLIT, ["approve_split:o_1", "change_split:o_1"])
    assert out == ("The proposed split of 500 cotton kurtas, due 20 Dec. Savitha, 60. Kavya, 60. Lakshmi, 40. "
                   "Please approve it, or change it.")
    assert "capacity" not in out and "set by leader" not in out


def test_payout_lines():
    assert spoken_version(SHARE, ["approve_payout:o_1", "query_payout:o_1"]) == (
        "Lakshmi, your share is ₹3,600. Do you approve the group payout?")
    out = spoken_version(LEADER_PAY, ["approve_payout:o_1", "change_payout:o_1"])
    assert "₹45,000" in out and "Lakshmi" not in out and "×" not in out


def test_other_messages_are_trimmed_by_general_rules():
    assert spoken_version("Noted. You have done 10 of 500 cotton kurtas.") == "Noted. You have done 10 of 500 cotton kurtas."
    assert spoken_version("Savitha, 60 cotton kurtas for you. Please deliver by the 20th. Thank you. Bye.") == (
        "Savitha, 60 cotton kurtas for you. Please deliver by the 20th.")
    assert spoken_version("Group view: 10 of 500 done (2%)\nKavya: 5\nMeena: 5") == "Group view: 10 of 500 done"
    assert "(" not in spoken_version("You earned ₹3,600 (40 × ₹90) so far. Good work.")


def test_voice_note_speaks_the_short_line_while_the_text_keeps_the_detail(monkeypatch):
    tg = VoiceTG()
    join(tg, LAKSHMI, "m_lakshmi")
    fake = FakeSpeech()
    monkeypatch.setattr(bot, "speech", fake)
    bot.deliver(tg, [OutboundMessage(to_member_id="m_lakshmi", text=QUOTE, speak=True,
                                     buttons=[Button(label="Approve", value="approve_quote:o_1"),
                                              Button(label="Change", value="change_quote:o_1")])])
    assert "labour 1.5 h × ₹60 = ₹90" in tg.to(LAKSHMI)[-1][1]  # full text, every figure
    [said] = [c[2] for c in fake.calls if c[0] == "tts"]
    assert "labour" not in said and "×" not in said and tg.voices
    assert "ಒಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ" in said and not any(c.isdigit() for c in said)  # numbers spoken as words
