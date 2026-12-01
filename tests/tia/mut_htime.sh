#!/usr/bin/env bash
# Mutants of rtl/control/tia_htime.v for tb/tia/tb_htime.sv: each must FAIL (run with +quick). Usage: tests/tia/mut_htime.sh  (log: logs/tia-htime-mutants.log)
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build/mut; L=logs/tia-htime-mutants.log; : > "$L"
V=rtl/control/tia_htime.v; SRC="rtl/control/tia_hdec.v rtl/datapath/tia_poly6.v"
m() { # name sed-expr
  n=$1; sed -E "$2" $V > build/mut/$n.v
  if cmp -s $V build/mut/$n.v; then echo "$n: MUTATION DID NOT APPLY" | tee -a "$L"; return; fi
  iverilog -g2012 -o build/mut/$n.vvp tb/tia/tb_htime.sv build/mut/$n.v $SRC >>"$L" 2>&1 || { echo "$n: COMPILE FAIL" | tee -a "$L"; return; }
  r=$(vvp -n build/mut/$n.vvp +quick | grep -E '^(PASS|FAIL:)'); echo "$n: $r" | tee -a "$L"; }
m hsync_late        's/hs_n  = upd2 \? \(\(sm_shs \| hs\) & ~sm_rhs\)/hs_n  = upd2 ? ((sm_shs | hs) \& ~d1rhs)/'
m no_comb           's/wire d_hbs = hmv \? lrhb : rhb;/wire d_hbs = rhb;/'
m wsync_never_clr   's/\) & ~shb_n;/);/'
m wsync_ignores_shb 's/wire wsl_n = .*/wire wsl_n = (wsync_s | wsl) \& ~(shb_n \& ~wsync_s);/'
m phi0_inverted     's/assign phi0 +=.*/assign phi0 = (l1t | q2);/'
m syn_and           's/assign syn       = hs \| vsync;/assign syn       = hs \& vsync;/'
m blk_no_vblank     's/assign blk       = ~hbn \| vblank;/assign blk       = ~hbn;/'
m aphi1_swap_aphi2  's/assign aphi1     = ap1;/assign aphi1     = ap2;/'
m rsync_ignored     's/wire \[1:0\] p_n    = rsyn \?/wire [1:0] p_n    = 1'"'"'b0 ?/'
m rst_hblank_off    's/hbn <= 1.b0;    hs <= 1.b0;/hbn <= 1'"'"'b1;    hs <= 1'"'"'b0;/'
m cburst_wrong      's/assign cburst    = ~cb;/assign cburst    = cb;/'
m ce_always         's/assign ce        = phi0_d & ~phi0;/assign ce        = ~phi0;/'
m rdy_inverted      's/assign rdy       = ~wsl;/assign rdy       = wsl;/'
