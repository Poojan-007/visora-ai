#!/usr/bin/env bash
# Run every test: backend (pytest) and frontend (Vitest). Exit non-zero if any fail.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
export PATH="$ROOT/.venv/bin:$PATH"

echo "▶ Backend tests (pytest, real models + index, fake Gemini where noted)"
(cd "$ROOT/backend" && python -m pytest -q -p no:cacheprovider)

echo "▶ Frontend tests (Vitest + Testing Library)"
(cd "$ROOT/frontend" && npx vitest run)

echo "✅ All tests passed"
