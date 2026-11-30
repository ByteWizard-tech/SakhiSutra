# lessons.md

Review at session start. Add one line per correction: date, mistake, rule.

- 2026-11-27: The skill template suggested SQLAlchemy + React; this project uses supabase-py and no Core frontend. Follow docs/TECH_STACK.md, not the generic template.
- 2026-11-27: supabase 2.34.1 needs httpx<0.29; httpx pinned to 0.28.1. Check pin compatibility with uv before locking versions.
- 2026-11-30: Committed with a failing test because the chain tested sed's exit code, not check.sh's. Gate commits on check.sh directly.
