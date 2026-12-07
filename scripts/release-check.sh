#!/usr/bin/env bash
# release-check: the whole 2600 evidence set on ONE commit, in sequence, into logs/release/<short-sha>/.  See scripts/README-release.md.
#   heavy make release-check [ARGS="--only sst --only mvt --layout"]     or   heavy scripts/release-check.sh [--only <item>]... [--layout]
# Items: mvt tia_random system_random inflight_res res_landing midline_res tia_model mvt_model sst [layout, opt-in]
set -u
cd "$(git rev-parse --show-toplevel)"
ALL="mvt tia_random system_random inflight_res res_landing midline_res tia_model mvt_model sst"
only=(); layout=0
while [ $# -gt 0 ]; do case $1 in --only) only+=("$2"); shift;; --layout) layout=1;; *) echo "usage: $0 [--only item]... [--layout]; items: $ALL layout" >&2; exit 2;; esac; shift; done
items=${only[*]:-$ALL}; [ $layout = 1 ] && items="$items layout"
for i in $items; do case " $ALL layout " in *" $i "*) ;; *) echo "release-check: unknown item $i" >&2; exit 2;; esac; done
SHA=$(git rev-parse --short=7 HEAD); FULL=$(git rev-parse HEAD)
DIRTY=""; [ -n "$(git status --porcelain --untracked-files=no)" ] && DIRTY="DIRTY tree (tracked files differ from $SHA)"
D=logs/release/$SHA; mkdir -p $D; R=tests/random/a2600
# A dirty rerun of --only keeps the other items' lines: the summary is rebuilt from per-item .res files.
now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
summarize() { # name, log -> one total line for summary.txt (the log's last line misleads for some runners)
  local n=$1 f=$2 t k
  case $n in
    tia_random) t=$(grep -c '^seed [0-9]*:' $f); k=$(grep '^seed [0-9]*:' $f | grep -v ' 0 differing' | sed 's/^seed \([0-9]*\):.*/\1/' | paste -sd,)
      echo "$(echo "$k" | tr ',' '\n' | grep -c .) of $t seeds differ${k:+ (seeds $k)}"; return;;
    inflight_res) t=$(grep -c '^part [A-Z]:' $f)
      k=$(grep '^part [A-Z]:' $f | grep -Ev ', 0 (line differences|differences|with a difference)' | sed 's/^part \([A-Z]\): .*, \([0-9]*\) .*/\1=\2/' | paste -sd,)
      if [ -n "$k" ]; then echo "$t parts, differences in $k"; else echo "$t parts, 0 differences"; fi; return;;
    sst) k=$(grep '^sst-rtl:' $f | tail -1); [ -n "$k" ] && { echo "$k" | cut -c1-160; return; };;
  esac
  grep -v '^[[:space:]]*$' $f | tail -1 | cut -c1-160
}
run_item() { # name, command...   -> $D/<name>.log (first line = sha), $D/<name>.res = "PASS|FAIL <detail>|start|end"
  local n=$1; shift; local s e rc
  s=$(now); { echo "commit $FULL${DIRTY:+ ($DIRTY)}"; echo "# $*"; } >$D/$n.log
  "$@" >>$D/$n.log 2>&1; rc=$?; e=$(now)
  local last; last=$(summarize $n $D/$n.log)
  local v=PASS; [ $rc = 0 ] || v="FAIL(rc=$rc)"
  echo "$v|$last|$s|$e|${DIRTY:+dirty}" >$D/$n.res; echo "[$n] $v  $last"
}
loop_model() { # run_mvt_model.py over every screenshot ROM that has a reference PNG
  local ok=0 n=0 t
  for png in build/mvt/refs/*/*_ntsc.png; do t=${png#build/mvt/refs/}; t=${t%_ntsc.png}; n=$((n+1))
    if python3 tests/random/run_mvt_model.py build/mvt "$t" >/tmp/rc_model.$$ 2>&1; then ok=$((ok+1)); else echo "FAIL $t"; tail -2 /tmp/rc_model.$$; fi
  done; rm -f /tmp/rc_model.$$; echo "mvt model: $ok/$n screenshot ROMs match the hardware PNG"; [ $ok = $n ] && [ $n -gt 0 ]
}
for it in $items; do case $it in
  mvt)           run_item mvt scripts/run_mvt.sh --all;;
  tia_random)    run_item tia_random python3 $R/run_tia.py --seeds 50 --ticks 40000;;
  system_random) run_item system_random python3 $R/run_a2600.py --seeds 200 --ticks 60000;;
  inflight_res)  run_item inflight_res python3 $R/run_inflight_res.py;;
  res_landing)   run_item res_landing python3 $R/run_res_landing.py;;
  midline_res)   run_item midline_res python3 $R/run_midline_res.py --arm all;;
  tia_model)     run_item tia_model python3 $R/check_tia_model.py;;
  mvt_model)     run_item mvt_model loop_model;;
  sst)           run_item sst make sst;;
  layout)        run_item layout synth/run.sh;;
esac; done
{ echo "release-check summary: commit $FULL"; [ -n "$DIRTY" ] && echo "NOTE: $DIRTY"
  for i in $ALL layout; do [ -f $D/$i.res ] || continue; IFS='|' read -r v l s e dd <$D/$i.res
    echo "$i: $v | $l | $s -> $e${dd:+ | dirty tree}"; done; } >$D/summary.txt
cat $D/summary.txt; grep -q ': FAIL' $D/summary.txt && exit 1; exit 0
