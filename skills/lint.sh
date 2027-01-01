#!/usr/bin/env bash
set -euo pipefail

# LoomRoute Lint (macOS / Linux)
# Usage: bash ./skills/lint.sh [--full]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

find_python313() {
    local candidates=()
    if [[ -n "${PYTHON:-}" ]]; then
        candidates=("$PYTHON")
    else
        candidates=(python3.13 python3 python)
    fi
    for cand in "${candidates[@]}"; do
        if command -v "$cand" >/dev/null 2>&1; then
            if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 13) else 1)" >/dev/null 2>&1; then
                echo "$cand"
                return 0
            fi
        fi
    done
    return 1
}

if ! PYTHON="$(find_python313)"; then
    echo "Error: LoomRoute requires Python 3.13 or newer. Set PYTHON=/path/to/python3.13 or install Python 3.13+." >&2
    exit 1
fi

FULL=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --full)
            FULL=1
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [--full]"
            exit 0
            ;;
        *)
            echo "Error: unknown argument '$1'. Usage: $0 [--full]" >&2
            exit 2
            ;;
    esac
done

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
