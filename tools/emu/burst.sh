#!/bin/bash
# burst.sh out.png key ... : like hpress.sh, all keys in quick succession (one process per run of keys), one screenshot at the end
#   'wN' = wait N tenths of a second
D=$(cd "$(dirname "$0")" && pwd); PY="$D/../../.venv/bin/python"; run=()
flush() { [ ${#run[@]} = 0 ] || "$PY" "$D/vpad.py" press "${run[@]}" >/dev/null; run=(); }
for k in "${@:2}"; do
  case "$k" in
    w[0-9]*) flush; n=${k#w}; sleep "$((n / 10)).$((n % 10))";;
    X) run+=(Circle);; Z) run+=(Cross);; S) run+=(Triangle);; A) run+=(Square);; Return) run+=(Start);; *) run+=("$k");;
  esac
done
flush; [ "$1" = /dev/null ] || { sleep 0.3; "$D/hshot.sh" "$1"; }
