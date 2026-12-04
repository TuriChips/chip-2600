#!/usr/bin/env bash
# chip-2600#326: run_mvt.sh --all must not re-wrap itself in heavy when already run under heavy (deadlock).
set -u
cd "$(git rev-parse --show-toplevel)"
eval "$(sed -n '/^holds_heavy_lock()/,/^}/p' scripts/run_mvt.sh)"
L=$(mktemp); trap 'rm -f $L' EXIT; export TURICHIPS_HEAVY_LOCK=$L; fail=0
chk() { [ "$2" = "$3" ] && echo "ok   $1" || { echo "FAIL $1 (got $2, want $3)"; fail=1; }; }
holds_heavy_lock; chk "no lock held -> wrap" $? 1
( exec 9>"$L"; holds_heavy_lock; echo $? ) > $L.o; chk "lock fd inherited -> no wrap" "$(cat $L.o)" 0; rm -f $L.o
flock "$L" bash -c "$(declare -f holds_heavy_lock); holds_heavy_lock; echo \$?" > $L.o; chk "under real flock -> no wrap" "$(cat $L.o)" 0; rm -f $L.o
# end to end: nested heavy-style flock must finish, not hang
timeout 20 flock "$L" bash -c "$(declare -f holds_heavy_lock); holds_heavy_lock && echo skip"  | grep -q skip; chk "nested run terminates" $? 0
exit $fail
