from core import config, llm, vision_check

REF = "https://abc.supabase.co/storage/v1/object/public/photos/ref.jpg"


def test_offline_lists_missing(capsys, monkeypatch):
    monkeypatch.delenv("SAMPLE_PHOTO_URL", raising=False)
    assert vision_check.main([]) == 1
    out = capsys.readouterr().out
    assert "GEMINI_API_KEY" in out and "REFERENCE_PHOTO_URL" in out and "sample URL" in out


def test_rejects_telegram_url_without_calling(capsys, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(config, "REFERENCE_PHOTO_URL", REF)
    monkeypatch.setattr(llm, "judge_photo", lambda *a: (_ for _ in ()).throw(AssertionError("called")))
    assert vision_check.main(["https://api.telegram.org/file/bot1:A/x.jpg"]) == 1
    assert "api.telegram.org" in capsys.readouterr().out


def test_live_path_prints_verdict_model_latency(capsys, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(config, "REFERENCE_PHOTO_URL", REF)

    def fake(sample, ref):
        llm.last_model = "gemini-3.5-flash"
        return False, "Hem is uneven."
    monkeypatch.setattr(llm, "judge_photo", fake)
    assert vision_check.main(["https://x.test/s.jpg"]) == 0
    out = capsys.readouterr().out
    assert "DIFFERENT: Hem is uneven." in out and "model: gemini-3.5-flash" in out and "latency:" in out


def test_no_verdict(capsys, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(config, "REFERENCE_PHOTO_URL", REF)
    monkeypatch.setattr(llm, "judge_photo", lambda *a: None)
    assert vision_check.main(["https://x.test/s.jpg"]) == 1
