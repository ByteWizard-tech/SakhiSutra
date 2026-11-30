"""Core stays channel-agnostic: no Telegram or speech/translation provider imports anywhere in core/ or shared/."""
import ast
from pathlib import Path

ROOT = Path(__file__).parent.parent
BANNED = ("telegram", "sarvam", "sarvamai", "bhashini", "channel")


def _imports(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_core_imports_nothing_speech_or_channel():
    bad = [(str(p.relative_to(ROOT)), m) for d in ("core", "shared") for p in (ROOT / d).rglob("*.py")
           for m in _imports(p) if m.split(".")[0].lower() in BANNED]
    assert bad == []
