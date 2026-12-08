"""What is SAID aloud is not what is WRITTEN. The text message keeps every detail; the voice note gets a short,
conversational version of it: no cost breakdowns, no member lists, no brackets or sums, and the action she must take.

Works on the English text Core produced, before translation, so Sarvam only ever translates and speaks the short line.
Known messages get a hand-written line; anything else is trimmed by general rules. Pure functions, no network.
"""
import re

_MONEY = r"₹[\d,]+(?:\.\d+)?"
_QUOTE = re.compile(rf"Fair price ({_MONEY}) per piece.*?Quote for (\d[\d,]*) (.+?): ({_MONEY})\.", re.S)
_GUESS = re.compile(rf"A guess of ({_MONEY}) would lose ({_MONEY})")
_SPLIT = re.compile(r"Proposed split of (\d+) (.+?), due ([^.\n]+)\.")
_LINES = re.compile(r"^([^\n:]+): (\d+)(?: \(set by leader\))?$", re.M)
_PAYOUT_LEADER = re.compile(rf"All (\d+) (.+?) delivered\..*?Total ({_MONEY})\.")
_SHARE = re.compile(rf"^(.+?), your share is ({_MONEY}) \(.*?\)\. (Do you approve the group payout\?)", re.S)
_BRACKETS = re.compile(r"\s*\([^)]*\)")
_SUM = re.compile(rf"(?:[\d.]+ ?[h×x] ?)?{_MONEY}(?: ?[×x+=] ?(?:{_MONEY}|[\d.]+ ?h?))+")
_SENTENCE = re.compile(r"(?<=[.?!])\s+")
MAX_SENTENCES = 2


def spoken_version(text: str, button_values: tuple[str, ...] | list[str] = ()) -> str:
    """The line to speak for this English message (equal to the text when it is already short and plain)."""
    kinds = {v.split(":")[0] for v in button_values}
    if "approve_quote" in kinds and (m := _QUOTE.search(text)):
        out = f"The fair price is {m[1]} per piece. The quote for {m[2]} {m[3]} is {m[4]}."
        if g := _GUESS.search(text):
            out += f" A guess of {g[1]} would lose {g[2]}."
        return out + " Please approve it, or change it."
    if "approve_split" in kinds and (m := _SPLIT.search(text)):  # each member's share IS the news: read them all
        shares = " ".join(f"{n}, {c}." for n, c in _LINES.findall(text))
        return (f"The proposed split of {m[1]} {m[2]}, due {m[3]}. {shares} Please approve it, or change it.")
    if "approve_payout" in kinds:
        if m := _SHARE.search(text):
            return f"{m[1]}, your share is {m[2]}. {m[3]}"
        if m := _PAYOUT_LEADER.search(text):
            return f"All {m[1]} {m[2]} are delivered. The total payout is {m[3]}. Please check the list and approve it."
    return _trim(text)


def _trim(text: str) -> str:
    """General rules for any other message: first paragraph only (member lists follow it), no brackets, no sums,
    at most two sentences."""
    first = text.split("\n")[0]
    first = _BRACKETS.sub("", first)
    first = _SUM.sub("", first)
    first = re.sub(r"\s{2,}", " ", first).strip(" :;,")
    parts = [p for p in _SENTENCE.split(first) if p.strip()]
    out = " ".join(parts[:MAX_SENTENCES]).strip()
    return out or text
