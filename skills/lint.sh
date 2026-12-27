#!/usr/bin/env bash
set -euo pipefail

# LoomRoute Lint (macOS / Linux)
# Usage: ./skills/lint.sh [--full]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c "import sys" >/dev/null 2>&1; then
    PYTHON="python"
fi

FULL=0
if [[ "${1:-}" == "--full" ]]; then
    FULL=1
fi

echo "=== LoomRoute Lint ==="
echo "Workspace: $ROOT_DIR"
echo ""

echo "[1/2] Validating structure, registries, guides, agents, and handoff memory..."
"$PYTHON" -B -X utf8 "$SCRIPT_DIR/loomroute_lint.py"

echo ""
if [[ "$FULL" -eq 1 ]]; then
    PATTERN="test_*.py"
else
    PATTERN="test_routes.py"
fi
echo "[2/2] Running automated tests ($PATTERN)..."
"$PYTHON" -B -X utf8 -m unittest discover -s "$SCRIPT_DIR/tests" -p "$PATTERN"

echo ""
echo "=== LoomRoute Lint: OK ==="
