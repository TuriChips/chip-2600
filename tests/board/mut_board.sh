#!/usr/bin/env bash
# Deliberately broken boards for tb/board/tb_board.sv (chip-2600#148): each mutant must FAIL.  Usage: tests/board/mut_board.sh [file]
# Default target: tb/board/mock_a2600.sv (mutation tags "// MOCK:<name>").  When rtl/top.v lands, pass it and adapt the sed
# expressions below to its net names (the S1 decode there is the same: A12 -> TIA CS0 / RIOT CS2, A7 -> TIA CS3 / RIOT CS1, A9 -> RIOT RS).
# Log: logs/board-mutants.log.
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build/mut; L=logs/board-mutants.log; : > "$L"
V=${1:-tb/board/mock_a2600.sv}
if [ "$V" = tb/board/mock_a2600.sv ]; then src="rtl/cpu/m6502.v rtl/cpu/m6502_alu.v rtl/cpu/m6502_control.v rtl/cpu/m6502_decode.v rtl/cpu/m6502_plan.v rtl/cpu/m6502_regs.v rtl/cpu/m6502_timing.v rtl/datapath/m6532.v"
else src="$(grep -v '^#' rtl/files.f | grep -v '^$' | grep -v 'rtl/top.v' | tr '\n' ' ')"; fi
# (A12 = 0 is always the TIA or the RIOT, so there is no "nothing selected" read on the console: a mutant for it would be equivalent.)
bad=0
m() { # name sed-expr
  n=$1; sed -E "$2" $V > build/mut/$n.sv
  if cmp -s $V build/mut/$n.sv; then echo "$n: MUTATION DID NOT APPLY" | tee -a "$L"; bad=1; return; fi
  iverilog -g2012 -o build/mut/$n.vvp tb/board/tb_board.sv build/mut/$n.sv $src >>"$L" 2>&1 || { echo "$n: COMPILE FAIL" | tee -a "$L"; bad=1; return; }
  r=$(vvp -n build/mut/$n.vvp | grep -E '^(PASS|FAIL: S1 board)'); echo "$n: $r" | tee -a "$L"
  case "$r" in PASS*) bad=1; echo "  ^ SURVIVED" | tee -a "$L";; esac; }
m tia_needs_a6        's/(wire sel_tia  = ~a\[12\] & ~a\[7\]);( *\/\/ MOCK:sel_tia)/wire sel_tia  = ~a[12] \& ~a[7] \& ~a[6];\2/'
m tia_ignores_a7      's/wire sel_tia  = ~a\[12\] & ~a\[7\];/wire sel_tia  = ~a[12];/'
m tia_ignores_a12     's/wire sel_tia  = ~a\[12\] & ~a\[7\];/wire sel_tia  = ~a[7];/'
m tia_needs_a9_low    's/wire sel_tia  = ~a\[12\] & ~a\[7\];/wire sel_tia  = ~a[12] \& ~a[7] \& ~a[9];/'
m tia_needs_a8_low    's/wire sel_tia  = ~a\[12\] & ~a\[7\];/wire sel_tia  = ~a[12] \& ~a[7] \& ~a[8];/'
m tia_a7_inverted     's/wire sel_tia  = ~a\[12\] & ~a\[7\];/wire sel_tia  = ~a[12] \& a[7];/'
m riot_cs1_a6         's/wire riot_cs1 = a\[7\];/wire riot_cs1 = a[6];/'
m riot_cs2_const0     's/wire riot_cs2_n = a\[12\];/wire riot_cs2_n = 1'"'"'b0;/'
m riot_rs_a8          's/wire riot_rs_n = a\[9\];/wire riot_rs_n = a[8];/'
m riot_rs_a10         's/wire riot_rs_n = a\[9\];/wire riot_rs_n = a[10];/'
m riot_rs_inverted    's/wire riot_rs_n = a\[9\];/wire riot_rs_n = ~a[9];/'
m cart_a_no_a11       's/assign cart_a = a\[11:0\];/assign cart_a = {1'"'"'b0, a[10:0]};/'
m cart_a_no_a10       's/assign cart_a = a\[11:0\];/assign cart_a = {a[11], 1'"'"'b0, a[9:0]};/'
m cart_a_swap_lo      's/assign cart_a = a\[11:0\];/assign cart_a = {a[11:2], a[0], a[1]};/'
m no_residue          's/\(res & ~tia_m\)/(8'"'"'h00 \& ~tia_m)/'
m residue_is_cart_d   's/\(res & ~tia_m\)/(cart_d \& ~tia_m)/'
m tia_drives_all      's/\(\(res & ~tia_m\) \| \(tia_v & tia_m\)\)/tia_v/'
m tia_mask_d7_only    's/\(ra <= 4.d7\) \? 8.hC0/(ra <= 4'"'"'d7) ? 8'"'"'h80/'
m tia_mask_d7d6_inpt  's/\(ra <= 4.d13\) \? 8.h80/(ra <= 4'"'"'d13) ? 8'"'"'hC0/'
m tia_e_f_drive       's/: 8.h00;   \/\/ MOCK:tia_mask/: 8'"'"'hC0;   \/\/ MOCK:tia_mask/'
m inpt_swapped        's/inpt\[ra - 4.d8\]/inpt[{ra[3:1], ~ra[0]} - 4'"'"'d8]/'
m inpt_idle_zero      's/\{inpt\[ra - 4.d8\], 7.d0\}/{1'"'"'b0, 7'"'"'d0}/'
m swcha_bit_swap      's/\.pa_in\(swcha_in\)/.pa_in({swcha_in[6], swcha_in[7], swcha_in[5:0]})/'
m swchb_wrong         's/\.pb_in\(swchb_in\)/.pb_in(~swchb_in)/'
m cart_d_ignored_hi   's/sel_cart \? cart_d :/sel_cart ? (a[11] ? 8'"'"'h00 : cart_d) :/'
m cart_leaks_into_ram 's/riot_oe \? riot_d : res/riot_oe ? (riot_d | (cart_d \& 8'"'"'h01)) : res/'
[ $bad = 0 ] && echo "board mutants: ALL KILLED" | tee -a "$L" || echo "board mutants: SOME SURVIVED OR DID NOT APPLY" | tee -a "$L"
exit $bad
