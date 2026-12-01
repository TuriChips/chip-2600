#!/usr/bin/env bash
# Self-check of tb/tia/tb_top.sv (T11): the bus/timing sections (+quick) must pass on the RTL and fail on each mutant of rtl/control/tia.v.
# Usage: tests/tia/selfcheck/top_mutants.sh   Log: logs/tia-top-mutants.log
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build logs; L=logs/tia-top-mutants.log; : > "$L"
SRC=$(grep -v '^#' rtl/files.f | grep -v m6532 | grep -v 'rtl/control/tia.v')
run() { # name file
  iverilog -g2012 -o build/topm.vvp tb/tia/tb_top.sv $SRC "$2" >>"$L" 2>&1 || { echo "$1: COMPILE FAIL" | tee -a "$L"; return 2; }
  out=$(vvp -n build/topm.vvp +quick); echo "$out" | grep -q '^PASS' && echo PASS || echo FAIL; }
r=$(run rtl rtl/control/tia.v); echo "rtl (unmutated): $r" | tee -a "$L"; rc=0; [ "$r" = PASS ] || rc=1
mut() { # name sed-expr
  sed -E "$2" rtl/control/tia.v > build/tia_mut.v
  cmp -s build/tia_mut.v rtl/control/tia.v && { echo "$1: MUTATION DID NOT APPLY" | tee -a "$L"; rc=1; return; }
  r=$(run "$1" build/tia_mut.v); echo "$1: $r (expected FAIL)" | tee -a "$L"; [ "$r" = FAIL ] || rc=1; }
mut cs2_active_high   's/wire sel = ~cs\[0\] & cs\[1\] & ~cs\[2\] & ~cs\[3\];/wire sel = ~cs[0] \& cs[1] \& cs[2] \& ~cs[3];/'
mut cs0_ignored       's/wire sel = ~cs\[0\] & cs\[1\]/wire sel = cs[1]/'
mut cs3_ignored       's/wire sel = (.*) & ~cs\[3\];/wire sel = \1;/'
mut doe_no_phi2       's/wire rd_en = phi2 & rw & sel;/wire rd_en = rw \& sel;/'
mut doe_no_rw         's/wire rd_en = phi2 & rw & sel;/wire rd_en = phi2 \& sel;/'
mut bus_always_sampled 's/if \(phi2\) begin/if (1'"'"'b1) begin/'
mut write_live        's/wire wr = ~phi2 & sel_l & ~rw_l;/wire wr = phi2 \& sel \& ~rw;/'
mut write_not_latched 's/wire wr = ~phi2 & sel_l & ~rw_l;/wire wr = ~phi2 \& sel \& ~rw;/'
[ $rc -eq 0 ] && echo "top mutants: ALL AS EXPECTED" | tee -a "$L" || echo "top mutants: UNEXPECTED" | tee -a "$L"
exit $rc
