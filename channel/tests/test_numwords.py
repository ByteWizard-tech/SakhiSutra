from channel.numwords import kannada_words, speakable


def test_kannada_number_words():
    assert kannada_words(0) == "ಸೊನ್ನೆ"
    assert kannada_words(10) == "ಹತ್ತು" and kannada_words(15) == "ಹದಿನೈದು" and kannada_words(19) == "ಹತ್ತೊಂಬತ್ತು"
    assert kannada_words(21) == "ಇಪ್ಪತ್ತೊಂದು" and kannada_words(45) == "ನಲವತ್ತೈದು" and kannada_words(60) == "ಅರವತ್ತು"
    assert kannada_words(99) == "ತೊಂಬತ್ತೊಂಬತ್ತು" and kannada_words(76) == "ಎಪ್ಪತ್ತಾರು" and kannada_words(33) == "ಮೂವತ್ತಮೂರು"
    assert kannada_words(210) == "ಇನ್ನೂರ ಹತ್ತು" and kannada_words(250) == "ಇನ್ನೂರ ಐವತ್ತು" and kannada_words(300) == "ಮುನ್ನೂರು"
    assert kannada_words(3600) == "ಮೂರು ಸಾವಿರ ಆರುನೂರು"
    assert kannada_words(45000) == "ನಲವತ್ತೈದು ಸಾವಿರ"
    assert kannada_words(150000) == "ಒಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ"


def test_speakable_replaces_amounts_and_counts_only_for_kannada():
    t = "Fair price ₹300. Quote for 500 kurtas ₹1,50,000, due 20th. Labour 1.5 h."
    out = speakable(t, "kn")
    assert "ಮುನ್ನೂರು ರೂಪಾಯಿ" in out and "ಐನೂರು kurtas" in out and "ಒಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ" in out
    assert "ಇಪ್ಪತ್ತು" in out and "1.5 h" in out and "₹" not in out and not any(c.isdigit() for c in out.replace("1.5", ""))
    assert speakable(t, "hi") == t and speakable(t, "en") == t
