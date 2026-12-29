#!/bin/bash
# pages.sh sheet.png count : turn N dialogue pages with short taps, a screenshot after each (about 0.7 s a page)
D=$(cd "$(dirname "$0")" && pwd); PY="$D/../../.venv/bin/python"; T=$(mktemp -d); f=()
for i in $(seq 10 $((9 + $2))); do
  "$PY" "$D/vpad.py" hold Circle 40 >/dev/null; sleep 0.45; "$D/hshot.sh" "$T/$i.png"; f+=("$T/$i.png")
done
"$PY" "$D/sheet.py" "$1" "${f[@]}"; rm -rf "$T"
