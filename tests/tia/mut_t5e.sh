#!/usr/bin/env bash
# T5E mutant self-check (chip-2600#349): each mutant of rtl/control/tia.v must make `tb_top +t5e_only` FAIL. Not part of run_tia.sh. About 40 s per mutant.
# Usage: tests/tia/mut_t5e.sh   Log: logs/tia-t5e-mutants.log
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build/mut logs; L=logs/tia-t5e-mutants.log; : > "$L"; rc=0
mut() { # name sed-expr
  n=$1; cp rtl/control/tia.v build/mut/tia.v; sed -i -E "$2" build/mut/tia.v
  cmp -s rtl/control/tia.v build/mut/tia.v && { echo "$n: MUTATION DID NOT APPLY" | tee -a "$L"; rc=1; return; }
  files=$(grep -v '^#' rtl/files.f | grep -v -e m6532 -e '^rtl/top.v$' | sed 's#^rtl/control/tia.v$#build/mut/tia.v#')
  iverilog -g2012 -o build/mut/$n.vvp tb/tia/tb_top.sv $files >>"$L" 2>&1 || { echo "$n: COMPILE FAIL" | tee -a "$L"; rc=1; return; }
  out=$(vvp -n build/mut/$n.vvp +t5e_only | grep -E 'T5E \(|^FAIL: T5E|^PASS|^FAIL: [0-9]' | sort | uniq -c | head -12); echo "== $n" >>"$L"; echo "$out" >>"$L"
  if echo "$out" | grep -q '^ *[0-9]* PASS'; then echo "$n: SURVIVED (bad)" | tee -a "$L"; rc=1; else echo "$n: killed" | tee -a "$L"; fi; }
mut ball_ignores_old      's/\.en\(vdelbl \? enabl_old : enabl_new\)/.en(enabl_new)/'
mut ball_ignores_new      's/\.en\(vdelbl \? enabl_old : enabl_new\)/.en(enabl_old)/'
mut missile0_en_on        's/\.en\(enam0\)/.en(1'"'"'b1)/'
mut missile0_en_inverted  's/\.en\(enam0\)/.en(~enam0)/'
# one extra colour clock of enable latency (s + 2 instead of s + 1) on M0 and on the ball
mut missile0_en_late      '/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m0/i reg en_dd; always @(posedge clk) if (!ccstep) en_dd <= enam0;
s/\.en\(enam0\)/.en(en_dd)/'
mut ball_en_late          '/tia_mbgfx u_gfx_bl/i reg enb_dd; always @(posedge clk) if (!ccstep) enb_dd <= (vdelbl ? enabl_old : enabl_new);
s/\.en\(vdelbl \? enabl_old : enabl_new\)/.en(enb_dd)/'
# missile 1: same extra latency (Beru's break on #438: ENAM1 was untested)
mut missile1_en_late      '/tia_mbgfx #\(\.MISSILE\(1\)\) u_gfx_m1/i reg en1_dd; always @(posedge clk) if (!ccstep) en1_dd <= enam1;
s/\.en\(enam1\)/.en(en1_dd)/'
# P1's collision input one colour clock late: relative to P1 the ball is then early, the case where it saw its enable without the read latency (seed 185, D6 must set)
mut p1_cx_late            '/tia_cx u_cx/i reg p1_dd; always @(posedge clk) if (!ccstep) p1_dd <= gfx_p1;
/tia_cx u_cx/s/\.p1\(gfx_p1\)/.p1(p1_dd)/'
exit $rc
