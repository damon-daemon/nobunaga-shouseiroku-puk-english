#!/bin/bash
# steps.sh sheet.png key ... : press each key, one screenshot after each ('w' = wait 1 s, no shot), contact sheet
D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); n=10; f=()
for k in "${@:2}"; do
  if [ "$k" = w ]; then sleep 1; continue; fi
  "$D/hpress.sh" "$T/$n.png" "$k"; f+=("$T/$n.png"); n=$((n+1))
done
"$D/../../.venv/bin/python" "$D/sheet.py" "$1" "${f[@]}"; rm -rf "$T"
