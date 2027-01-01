#!/usr/bin/env bash
set -euo pipefail

# Launch any configured CLI agent from the LoomRoute root or any registered project folder.
# Configure built-in agents in skills/agents.json and personal overrides in skills/agents.local.json.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROUTER="$SCRIPT_DIR/loomroute.py"
PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c "import sys" >/dev/null 2>&1; then
    PYTHON="python"
fi

MODE="run"
CHECK=0
AGENT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --list|-l)
            MODE="list"
            shift
            ;;
        --print|-p)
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
            echo "  $0 --print             Print universal prompt for any agent"
            exit 0
            ;;
        *)
            AGENT="$1"
            shift
            ;;
    esac
done

if [[ "$MODE" == "list" ]]; then
    "$PYTHON" -B -X utf8 -c '
import json, subprocess, sys
out = subprocess.check_output([sys.executable, "-B", "-X", "utf8", sys.argv[1], "agents"], text=True)
items = json.loads(out)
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
    if [[ "$CHECK" -eq 1 ]]; then
        exec "$PYTHON" -B -X utf8 "$ROUTER" launch --print
    fi
    "$PYTHON" -B -X utf8 -c '
import json, subprocess, sys
out = subprocess.check_output([sys.executable, "-B", "-X", "utf8", sys.argv[1], "launch", "--print"], text=True)
plan = json.loads(out)
owner, rev = plan["owner"], plan["revision"]
print(f"LoomRoute | {owner} | revision {rev}\n")
print("Paste this into any AI agent chat (IDE, CLI, or web):")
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
    print(proc.stdout or proc.stderr, file=sys.stderr)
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
