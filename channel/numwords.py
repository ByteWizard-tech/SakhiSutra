"""Numbers for the VOICE only. Sarvam's text-to-speech misreads Kannada digits: "₹210" and "₹250" were both spoken as
"200" (found by speaking each and transcribing it back). The same amounts written as words came back exact. So the
spoken line carries number WORDS; the written message keeps digits.

Kannada only (the demo language). Other languages pass through unchanged.
"""
import re

_ONES = ["", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು"]
_TEENS = ["ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು", "ಹದಿನೈದು", "ಹದಿನಾರು", "ಹದಿನೇಳು", "ಹದಿನೆಂಟು",
          "ಹತ್ತೊಂಬತ್ತು"]
# tens: (word alone, stem used before a unit). The unit joins the stem: stem + vowel sign / word.
_TENS = {2: ("ಇಪ್ಪತ್ತು", "ಇಪ್ಪತ್ತ"), 3: ("ಮೂವತ್ತು", "ಮೂವತ್ತ"), 4: ("ನಲವತ್ತು", "ನಲವತ್ತ"), 5: ("ಐವತ್ತು", "ಐವತ್ತ"),
         6: ("ಅರವತ್ತು", "ಅರವತ್ತ"), 7: ("ಎಪ್ಪತ್ತು", "ಎಪ್ಪತ್ತ"), 8: ("ಎಂಬತ್ತು", "ಎಂಬತ್ತ"), 9: ("ತೊಂಬತ್ತು", "ತೊಂಬತ್ತ")}
_JOIN = {1: "ೊಂದು", 2: "ೆರಡು", 3: "ಮೂರು", 4: "ನಾಲ್ಕು", 5: "ೈದು", 6: "ಾರು", 7: "ೇಳು", 8: "ೆಂಟು", 9: "ೊಂಬತ್ತು"}
# hundreds: (alone, before a remainder)
_HUNDREDS = {1: ("ನೂರು", "ನೂರ"), 2: ("ಇನ್ನೂರು", "ಇನ್ನೂರ"), 3: ("ಮುನ್ನೂರು", "ಮುನ್ನೂರ"), 4: ("ನಾನೂರು", "ನಾನೂರ"),
             5: ("ಐನೂರು", "ಐನೂರ"), 6: ("ಆರುನೂರು", "ಆರುನೂರ"), 7: ("ಏಳುನೂರು", "ಏಳುನೂರ"),
             8: ("ಎಂಟುನೂರು", "ಎಂಟುನೂರ"), 9: ("ಒಂಬೈನೂರು", "ಒಂಬೈನೂರ")}


def _below_100(n: int) -> str:
    if n < 10:
        return _ONES[n]
    if n < 20:
        return _TEENS[n - 10]
    t, o = divmod(n, 10)
    return _TENS[t][0] if o == 0 else _TENS[t][1] + _JOIN[o]


def _below_1000(n: int) -> str:
    h, r = divmod(n, 100)
    if h == 0:
        return _below_100(r)
    return _HUNDREDS[h][0] if r == 0 else f"{_HUNDREDS[h][1]} {_below_100(r)}"


def kannada_words(n: int) -> str:
    """0 .. 99,99,999 in Indian grouping: lakh, thousand, hundred."""
    if n == 0:
        return "ಸೊನ್ನೆ"
    if n >= 10_000_000:
        return str(n)  # beyond what a payout needs: leave the digits
    parts = []
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if lakh:
        parts.append(f"{_below_100(lakh)} ಲಕ್ಷ")
    if thousand:
        parts.append(f"{_below_100(thousand)} ಸಾವಿರ")
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


_NUMBER = re.compile(r"(₹ ?)?(\d+(?:,\d{2,3})*)(\.\d+)?(?:st|nd|rd|th)?")


def speakable(text: str, lang: str) -> str:
    """Digits to words for TTS (Kannada only). ₹ becomes the word for rupees. Decimals (1.5 h) are left as written."""
    if lang != "kn":
        return text

    def sub(m):
        if m.group(3):
            return m.group(0)
        return kannada_words(int(m.group(2).replace(",", ""))) + (" ರೂಪಾಯಿ" if m.group(1) else "")

    return _NUMBER.sub(sub, text)
