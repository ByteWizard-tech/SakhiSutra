"""Live check of the Gemini intent parser: python -m core.llm_check

With GEMINI_API_KEY set, sends each phrase below to Gemini (10 s timeout) and prints the parsed result and its
source ("gemini", or "rules" if Gemini failed or returned invalid JSON). Without a key it says so and exits 1.
"""
import json
import sys

from core import config, llm
from core.intents import parse_intent, parse_rules

PHRASES = [
    "500 cotton kurtas, delivery in 20 days",
    "We got an order for 500 kurtas within 20 days",
    "500 kurtas in 3 weeks",
    "I completed ten kurtas",
    "I finished 10 kurtas today",
    "I made 10 but my machine broke",
    "I am delayed, my child is sick",
    "How much have I earned?",
    "how much money did I get",
    "My payment?",
    "naanu hattu kurta mugiside",  # Kannada in Latin script: "I finished ten kurtas"
    "Nanu eshtu sampadisiddini?",  # Kannada in Latin script: "How much have I earned?"
    "मैंने 15 कुर्ते पूरे किए",  # Hindi: "I finished 15 kurtas"
    "ನಾನು 10 ಕುರ್ತಾ ಮುಗಿಸಿದೆ",  # Kannada: "I finished 10 kurtas"
    "Order of 200 bags, need in 2 weeks",
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252; we print ₹ and →
    if not config.GEMINI_API_KEY:
        print("GEMINI_API_KEY is not set; nothing sent. Offline rules give:")
        for p in PHRASES:
            print(f"  {p!r:52} -> {json.dumps(parse_rules(p))}")
        return 1
    print(f"Models {config.GEMINI_MODELS} (in order), timeout {config.GEMINI_TIMEOUT_S}s per call")
    for p in PHRASES:
        r = parse_intent(p)
        by = f"  [{llm.last_model}]" if r["source"] == "gemini" else ""
        print(f"  {p!r:52} -> {json.dumps(r, ensure_ascii=False)}{by}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
