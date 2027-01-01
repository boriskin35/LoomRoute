#!/usr/bin/env bash
set -euo pipefail

# Launch any configured CLI agent from the LoomRoute root or any registered project folder.
# Configure built-in agents in skills/agents.json and personal overrides in skills/agents.local.json.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROUTER="$SCRIPT_DIR/loomroute.py"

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

MODE="run"
CHECK=0
AGENT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --list|-l)
            if [[ "$MODE" != "run" ]]; then
                echo "Error: conflicting flags (--list cannot be combined with --print)." >&2
                exit 2
            fi
            MODE="list"
            shift
            ;;
        --print|-p)
            if [[ "$MODE" != "run" ]]; then
                echo "Error: conflicting flags (--print cannot be combined with --list)." >&2
                exit 2
            fi
            MODE="print"
            shift
            ;;
        --check|-c)
            CHECK=1
            shift
            ;;
        -h|--help)
            echo "Usage:"
            echo "  $0 <agent> [--check]   Launch a configured CLI agent"
            echo "  $0 --list              Show installed and configured agents"
            echo "  $0 --print [--check]   Print universal prompt for any agent"
            exit 0
            ;;
        -*)
            echo "Error: unknown option '$1'. Run $0 --help for usage." >&2
            exit 2
            ;;
        *)
            if [[ -n "$AGENT" ]]; then
                echo "Error: multiple agent names provided ('$AGENT' and '$1'). Specify only one agent." >&2
                exit 2
            fi
            AGENT="$1"
            shift
            ;;
    esac
done

if [[ "$MODE" == "list" ]]; then
    if [[ -n "$AGENT" || "$CHECK" -eq 1 ]]; then
        echo "Error: --list cannot be combined with an agent name or --check." >&2
        exit 2
    fi
    "$PYTHON" -B -X utf8 -c '
import json, subprocess, sys
proc = subprocess.run([sys.executable, "-B", "-X", "utf8", sys.argv[1], "agents"], capture_output=True, text=True)
if proc.returncode != 0:
    msg = (proc.stdout or proc.stderr).strip()
    try:
        err = json.loads(msg).get("error", msg)
    except Exception:
        err = msg
    print(f"Error: {err}", file=sys.stderr)
    sys.exit(proc.returncode)
items = json.loads(proc.stdout)
print("Configured LoomRoute CLI agents (skills/agents.json + skills/agents.local.json):")
for i in items:
    status = "[OK]" if i["installed"] else "[not found]"
    src = " (local)" if i["source"] == "local" else ""
    name, label = i["name"], i["label"]
    print(f"  {status:<11} {name:<12} {label}{src}")
' "$ROUTER"
    exit 0
fi

if [[ "$MODE" == "print" ]]; then
    if [[ -n "$AGENT" ]]; then
        echo "Error: --print cannot be combined with an agent name ('$AGENT')." >&2
        exit 2
    fi
    if [[ "$CHECK" -eq 1 ]]; then
        exec "$PYTHON" -B -X utf8 "$ROUTER" launch --print
    fi
    "$PYTHON" -B -X utf8 -c '
import json, subprocess, sys
proc = subprocess.run([sys.executable, "-B", "-X", "utf8", sys.argv[1], "launch", "--print"], capture_output=True, text=True)
if proc.returncode != 0:
    msg = (proc.stdout or proc.stderr).strip()
    try:
        err = json.loads(msg).get("error", msg)
    except Exception:
        err = msg
    print(f"Error: {err}", file=sys.stderr)
    sys.exit(proc.returncode)
plan = json.loads(proc.stdout)
owner, rev = plan["owner"], plan["revision"]
print(f"LoomRoute | {owner} | revision {rev}\n")
print("Paste this into any AI agent chat (requires local folder and terminal access):")
print(plan["prompt"])
' "$ROUTER"
    exit 0
fi

if [[ -z "$AGENT" ]]; then
    echo "Error: specify an agent name, --list, or --print. Run $0 --help for usage." >&2
    exit 1
fi

if [[ "$CHECK" -eq 1 ]]; then
    exec "$PYTHON" -B -X utf8 "$ROUTER" launch "$AGENT"
fi

"$PYTHON" -B -X utf8 -c '
import json, os, subprocess, sys
router, agent = sys.argv[1], sys.argv[2]
proc = subprocess.run([sys.executable, "-B", "-X", "utf8", router, "launch", agent], capture_output=True, text=True)
if proc.returncode != 0:
    msg = (proc.stdout or proc.stderr).strip()
    try:
        err = json.loads(msg).get("error", msg)
    except Exception:
        err = msg
    print(f"Error: {err}", file=sys.stderr)
    sys.exit(proc.returncode)
plan = json.loads(proc.stdout)
if not plan["installed"]:
    cmd, ag = plan["command"], plan["agent"]
    print(f"CLI {cmd!r} for agent {ag!r} was not found in PATH.", file=sys.stderr)
    sys.exit(1)
owner, rev = plan["owner"], plan["revision"]
print(f"LoomRoute | {owner} | revision {rev}")
changed = plan.get("changed") or []
if changed:
    count = len(changed)
    print(f"Changed since last checkpoint: {count} file(s)")
if plan["mode"] == "manual":
    label = plan["label"]
    print(f"{label} -- paste this prompt if LoomRoute rules are not loaded automatically:")
    print(plan["prompt"])
sys.stdout.flush()
sys.stderr.flush()
os.execv(plan["executable"], [plan["executable"], *plan["arguments"]])
' "$ROUTER" "$AGENT"
