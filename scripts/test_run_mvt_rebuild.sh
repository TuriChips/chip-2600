#!/usr/bin/env bash
# chip-2600#191: run_mvt.sh must rebuild when RTL (or the stub / harness) is newer than the binary, and not otherwise.
set -u
cd "$(git rev-parse --show-toplevel)"
eval "$(sed -n '/^needs_build()/,/^}/p' scripts/run_mvt.sh)"
BIN=$(mktemp -d); trap 'rm -rf $BIN' EXIT; fail=0
chk() { needs_build; got=$?; [ $got = $2 ] && echo "ok   $1" || { echo "FAIL $1 (got $got, want $2)"; fail=1; }; }
f=$(find rtl -type f | head -1); [ -n "$f" ] || { echo "no rtl files"; exit 2; }
stub=0; chk "no binary -> build" 0
touch $BIN/Va2600; chmod +x $BIN/Va2600; touch -d '+1 hour' $BIN/Va2600
chk "RTL mode, up to date -> no build" 1
orig=$(stat -c %y "$f"); touch -d '+2 hour' "$f"; chk "RTL mode, rtl touched -> build" 0; touch -d "$orig" "$f"
stub=1; chk "stub mode, up to date -> no build" 1
touch -d '+2 hour' tests/mvt/a2600_stub.sv; chk "stub mode, stub touched -> build" 0; touch -d "$orig" tests/mvt/a2600_stub.sv
exit $fail
