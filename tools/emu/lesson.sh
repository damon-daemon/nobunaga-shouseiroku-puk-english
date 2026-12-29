#!/bin/bash
# lesson.sh CHAPTER LESSON : headless game at the start of a tutorial lesson (build/states/tutorial_menu.sav + the current build injected)
# Stops the running headless DuckStation first (headless.sh stop: check pgrep -a AppRun). Then use pages.sh to turn the pages.
D=$(cd "$(dirname "$0")" && pwd); R="$D/../.."; cd "$R" || exit 1
rep() { for ((i = 1; i < $1; i++)); do echo Down w2; done; }
"$D/headless.sh" stop; rm -rf build/inject_last
("$D/headless.sh" build/nobunaga_shouseiroku_puk_en.cue build/states/tutorial_menu.sav >/dev/null 2>&1)
for i in $(seq 20); do sleep 0.5; .venv/bin/python tools/emu/inject.py 2>/dev/null && break; done
"$D/burst.sh" "${3:-/dev/null}" w8 $(rep "$1") X w15 $(rep "$2") w2
"$D/burst.sh" /dev/null X w40
