#!/usr/bin/env bash
# T5G mutant self-check (chip-2600#440): each mutant of rtl/control/tia.v must make `tb_top +t5g_only` FAIL. Not part of run_tia.sh. About 10 s per mutant.
# Usage: tests/tia/mut_t5g.sh   Log: logs/tia-t5g-mutants.log
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build/mut logs; L=logs/tia-t5g-mutants.log; : > "$L"; rc=0
mut() { # name sed-expr
  n=$1; cp rtl/control/tia.v build/mut/tia.v; sed -i -E "$2" build/mut/tia.v
  cmp -s rtl/control/tia.v build/mut/tia.v && { echo "$n: MUTATION DID NOT APPLY" | tee -a "$L"; rc=1; return; }
  files=$(grep -v '^#' rtl/files.f | grep -v -e m6532 -e '^rtl/top.v$' | sed 's#^rtl/control/tia.v$#build/mut/tia.v#')
  iverilog -g2012 -o build/mut/$n.vvp tb/tia/tb_top.sv $files >>"$L" 2>&1 || { echo "$n: COMPILE FAIL" | tee -a "$L"; rc=1; return; }
  out=$(vvp -n build/mut/$n.vvp +t5g_only | grep -E 'T5G \(|^FAIL: T5G|^PASS|^FAIL: [0-9]' | sort | uniq -c | head -12); echo "== $n" >>"$L"; echo "$out" >>"$L"
  if echo "$out" | grep -q '^ *[0-9]* PASS'; then echo "$n: SURVIVED (bad)" | tee -a "$L"; rc=1; else echo "$n: killed" | tee -a "$L"; fi; }
# RESMPx read live at the output instead of one colour clock late (the gate bypasses the F2 latch): the block's registered lock is dropped and RESMPx gates the pixel at once
mut missile0_resmp_live   '/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m0/i wire gfx_m0_r;
s/(u_gfx_m0 .*)\.lock\(resmp0\), \.gfx\(gfx_m0\)/\1.lock(1'"'"'b0), .gfx(gfx_m0_r)/
/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m1/i assign gfx_m0 = gfx_m0_r \& ~resmp0;'
mut missile1_resmp_live   '/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m1/i wire gfx_m1_r;
s/(u_gfx_m1 .*)\.lock\(resmp1\), \.gfx\(gfx_m1\)/\1.lock(1'"'"'b0), .gfx(gfx_m1_r)/
/tia_mbgfx u_gfx_bl/i assign gfx_m1 = gfx_m1_r \& ~resmp1;'
# one extra colour clock of latency on the gate: RESMP0 delayed by one colour clock (output only; the lock path in tia_objpos keeps the live resmp0)
mut missile0_resmp_late   '/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m0/i reg rm_dd; always @(posedge clk) if (!ccstep) rm_dd <= resmp0;
s/(u_gfx_m0 .*)\.lock\(resmp0\)/\1.lock(rm_dd)/'
# the gate dropped altogether
mut missile1_resmp_late   '/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m1/i reg rm1_dd; always @(posedge clk) if (!ccstep) rm1_dd <= resmp1;
s/(u_gfx_m1 .*)\.lock\(resmp1\)/\1.lock(rm1_dd)/'
mut missile0_resmp_ignored 's/(u_gfx_m0 .*)\.lock\(resmp0\)/\1.lock(1'"'"'b0)/'
exit $rc
