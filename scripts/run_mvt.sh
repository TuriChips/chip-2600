#!/usr/bin/env bash
# MVT runner for TOP=a2600 (spec 9 item 1, 2.3).  chip-2600#119.  Nothing from MVT is committed (rule 9).
#   scripts/run_mvt.sh <sub>/<test>      one ROM, e.g. harness/pass     (the ROM must be in build/mvt/roms/<sub>/<test>_ntsc.a26)
#   scripts/run_mvt.sh --all             all 81 ROMs, one at a time, through `heavy`, final "N/54 self-tests, M/27 screenshots"
#   scripts/run_mvt.sh --stub ...        build against tests/mvt/a2600_stub.sv (NOT the 2600) instead of rtl/
#   scripts/run_mvt.sh --check           stub run of one self-test and one screenshot + PNG round trip (the dry run)
# A ROM is a screenshot test iff build/mvt/refs/<sub>/<test>_ntsc.png exists (27 of 81), else a self-test (54).
# Self-test: PASS = $A5, FAIL = $5A at RAM $80 (mirrors per spec 8.1), a fail prints $81..$83. Budget: BUDGET_FRAMES
#   frames of 262 lines (default 600, stated again in every result line); no verdict in that time = FAIL (NONE).
# Screenshot: FRAME_NUMBER-th frame (8, missingno common/mod.rs:116-122), 160 x lines of 7-bit codes, compared
#   pixel-exact and for height with the reference PNG. Our frame is written to logs/mvt/<sub>/<test>.png.
# The real a2600 RTL is rtl/files.f for TOP=a2600; until it exists run with --stub (output says STUB loudly).
set -u
cd "$(git rev-parse --show-toplevel)"
MVT=build/mvt; OUT=build/mvt-sim; LOGD=logs/mvt; BUDGET_FRAMES=${BUDGET_FRAMES:-600}
stub=0; all=0; check=0; roms=()
for a in "$@"; do case $a in --stub) stub=1;; --all) all=1;; --check) check=1; stub=1;; *) roms+=("$a");; esac; done
[ $all = 0 ] && [ $check = 0 ] && [ ${#roms[@]} = 0 ] && { sed -n 2,13p "$0"; exit 2; }
[ -d $MVT/roms ] || sw/fetch_mvt.sh || exit 2

if [ $stub = 1 ]; then SRC=tests/mvt/a2600_stub.sv; BIN=$OUT/stub; TAG="STUB (tests/mvt/a2600_stub.sv, not the 2600)"
else
  [ -f rtl/files.f ] && grep -rqE '^[[:space:]]*module[[:space:]]+a2600\b' rtl || { echo "run_mvt: no a2600 RTL on this branch yet; use --stub for the dry run" >&2; exit 2; }
  SRC="-f rtl/files.f"; BIN=$OUT/rtl; TAG="RTL"
fi
mkdir -p $OUT $LOGD
needs_build() { # 0 = (re)build: no binary, harness newer, or the sources (stub file / rtl tree incl. files.f) newer
  [ -x $BIN/Va2600 ] || return 0
  [ tests/mvt/mvt_main.cpp -nt $BIN/Va2600 ] && return 0
  if [ $stub = 1 ]; then [ tests/mvt/a2600_stub.sv -nt $BIN/Va2600 ] && return 0
  else [ -n "$(find rtl -type f -newer $BIN/Va2600 -print -quit)" ] && return 0; fi
  return 1
}
if needs_build; then
  verilator --cc --exe --build -O1 -Wno-fatal --top-module a2600 -Mdir $BIN $SRC $PWD/tests/mvt/mvt_main.cpp -o Va2600 >$OUT/build-$(basename $BIN).log 2>&1 \
    || { echo "run_mvt: verilator build failed, see $OUT/build-$(basename $BIN).log" >&2; tail -20 $OUT/build-$(basename $BIN).log >&2; exit 2; }
fi

run_one() { # <sub>/<test>  -> prints one result line; sets KIND=self|shot and OK=1|0
  local id=$1 rom=$MVT/roms/${1%/*}/${1#*/}_ntsc.a26 ref=$MVT/refs/${1%/*}/${1#*/}_ntsc.png
  [ -f "$rom" ] || { echo "$id: ERROR no ROM $rom"; KIND=self; OK=0; return; }
  mkdir -p $LOGD/${id%/*}
  if [ -f "$ref" ]; then
    KIND=shot; local codes=$OUT/${id//\//_}.codes r
    r=$($BIN/Va2600 shot "$rom" $codes) || { echo "$id: ERROR harness"; OK=0; return; }
    case $r in
      "FRAME NONE"*) echo "$id: SHOT FAIL $r [$TAG]"; OK=0;;
      *) r2=$(python3 -I scripts/mvt_cmp.py cmp $MVT $codes "$ref" $LOGD/$id.png) || r2="SHOT FAIL (compare error)"
         echo "$id: $r2 ($r) [$TAG]"; case $r2 in "SHOT PASS"*) OK=1;; *) OK=0;; esac;;
    esac
  else
    KIND=self; local r; r=$($BIN/Va2600 selftest "$rom" $BUDGET_FRAMES) || { echo "$id: ERROR harness"; OK=0; return; }
    echo "$id: $r [$TAG]"; case $r in "VERDICT PASS"*) OK=1;; *) OK=0;; esac
  fi
}

if [ $check = 1 ]; then # dry run, stub only; no MVT ROM needed beyond a 4 KB image, so use two real ones if fetched
  python3 -I scripts/mvt_cmp.py roundtrip $MVT || exit 1
  first_self=$(cd $MVT/roms && for f in */*_ntsc.a26; do b=${f%_ntsc.a26}; [ -f ../refs/$b'_ntsc.png' ] || { echo $b; break; }; done)
  first_shot=$(cd $MVT/refs && ls */*_ntsc.png | head -1); first_shot=${first_shot%_ntsc.png}
  run_one "$first_self"; run_one "$first_shot"
  # harness line-count check (chip-2600#182): stub sets VSYNC mid-line, 3 VSYNC lines => 262-3 = 259 frame lines, not 258.
  r=$($BIN/Va2600 shot $MVT/roms/${first_shot%/*}/${first_shot#*/}_ntsc.a26 $OUT/check.codes); echo "check: $r"
  case $r in *" lines=259 "*) echo "check: LINES PASS (mid-line VSYNC does not swallow a line)";; *) echo "check: LINES FAIL expected lines=259"; exit 1;; esac
  exit 0
fi

# chip-2600#326: heavy's flock leaves the lock fd open in everything it runs; if we hold it already, a second heavy would wait on ourselves forever.
holds_heavy_lock() {
  local lock="${TURICHIPS_HEAVY_LOCK:-/tmp/turichips-heavy.lock}" f
  for f in /proc/self/fd/*; do [ "$(readlink "$f" 2>/dev/null)" = "$lock" ] && return 0; done
  return 1
}

if [ $all = 1 ]; then
  if [ -z "${MVT_UNDER_HEAVY:-}" ] && ! holds_heavy_lock; then exec env MVT_UNDER_HEAVY=1 heavy "$0" "$@"; fi
  ns=0; ps=0; nt=0; pt=0
  while read -r _ f; do
    id=${f%_ntsc.a26}; run_one "$id"
    if [ $KIND = self ]; then ns=$((ns+1)); ps=$((ps+OK)); else nt=$((nt+1)); pt=$((pt+OK)); fi
  done < sw/mvt-roms.sha256
  echo "MVT $TAG: $ps/$ns self-tests, $pt/$nt screenshots (budget $BUDGET_FRAMES frames per self-test; expected 54 and 27)"
  [ $ps = 54 ] && [ $pt = 27 ] && exit 0 || exit 1
fi
rc=0; for id in "${roms[@]}"; do run_one "$id"; [ $OK = 1 ] || rc=1; done; exit $rc
