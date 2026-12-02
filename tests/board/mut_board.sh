#!/usr/bin/env bash
# Deliberately broken boards for tb/board/tb_board.sv (chip-2600#148): each mutant must FAIL.  Usage: tests/board/mut_board.sh [file]
# Default target: tb/board/mock_a2600.sv (mutation tags "// MOCK:<name>").  When rtl/top.v lands, pass it and adapt the sed
# expressions below to its net names (the S1 decode there is the same: A12 -> TIA CS0 / RIOT CS2, A7 -> TIA CS3 / RIOT CS1, A9 -> RIOT RS).
# Log: logs/board-mutants.log (mock), logs/board-mutants-rtl.log (rtl/top.v).
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build/mut; L=logs/board-mutants.log; [ "${1:-}" = rtl/top.v ] && L=logs/board-mutants-rtl.log; : > "$L"
V=${1:-tb/board/mock_a2600.sv}
if [ "$V" = rtl/top.v ]; then   # the bench needs the cyc pin (spec PR #158); add it to a scratch copy if top.v doesn't have it yet
  mkdir -p build/mut; if grep -q 'output wire *cyc' $V; then cp $V build/mut/top_base.v
  else sed -e 's/^    output wire        rw$/    output wire        rw, output wire cyc/' -e 's/^    wire ce   = .*/&\n    assign cyc = ce;/' $V > build/mut/top_base.v; fi
  V=build/mut/top_base.v; fi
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
if [ "$V" = tb/board/mock_a2600.sv ]; then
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
else
  # What the 6507 receives (cpu_din) is a different net from the d tap; each of these changes only cpu_din (Beru, #154 review).
m cpu_tia_zero        's/assign cpu_din  = (.*);/assign cpu_din  = (~a12 \& ~a7) ? 8'"'"'h00 : (\1);/'
m cpu_undriven_zero   's/assign cpu_din  = \(c_d & c_oe\) \| \(res & ~c_oe\);/assign cpu_din  = (c_d \& c_oe);/'
m cpu_riot_io_inv     's/assign cpu_din  = (.*);/assign cpu_din  = (a7 \& a9 \& ~a12) ? ~(\1) : (\1);/'
m cpu_ram_bit0        's/assign cpu_din  = (.*);/assign cpu_din  = (a7 \& ~a9 \& ~a12) ? ((\1) ^ 8'"'"'h01) : (\1);/'
m cpu_cart_bit7       's/assign cpu_din  = (.*);/assign cpu_din  = a12 ? ((\1) ^ 8'"'"'h80) : (\1);/'
m cpu_tia_d6_inv      's/assign cpu_din  = (.*);/assign cpu_din  = (~a12 \& ~a7) ? ((\1) ^ 8'"'"'h40) : (\1);/'
m cpu_resid_wrong     's/assign cpu_din  = \(c_d & c_oe\) \| \(res & ~c_oe\);/assign cpu_din  = (c_d \& c_oe) | (~res \& ~c_oe);/'
m tia_cs_a6           's/\.cs\(\{a7, 1.b0, 1.b1, a12\}\)/.cs({a7, cpu_a[6], 1'"'"'b1, a12})/'
m tia_cs_a7_ign       's/\.cs\(\{a7, 1.b0, 1.b1, a12\}\)/.cs({1'"'"'b0, 1'"'"'b0, 1'"'"'b1, a12})/'
m tia_cs_a12_ign      's/\.cs\(\{a7, 1.b0, 1.b1, a12\}\)/.cs({a7, 1'"'"'b0, 1'"'"'b1, 1'"'"'b0})/'
m riot_rs_a8          's/\.rs_n\(a9\)/.rs_n(cpu_a[8])/'
m riot_cs1_a6         's/\.cs1\(a7\)/.cs1(cpu_a[6])/'
m riot_cs2_const0     's/\.cs2_n\(a12\)/.cs2_n(1'"'"'b0)/'
m riot_ram_a_bit      's/\.rw\(cpu_rw\), \.a\(cpu_a\[6:0\]\)/.rw(cpu_rw), .a({cpu_a[6:2], cpu_a[0], cpu_a[1]})/'
m tia_a54_swap        's/\.a\(cpu_a\[5:0\]\)/.a({cpu_a[4], cpu_a[5], cpu_a[3:0]})/'
m tia_a5_zero         's/\.a\(cpu_a\[5:0\]\)/.a({1'"'"'b0, cpu_a[4:0]})/'
m tia_a4_zero         's/\.a\(cpu_a\[5:0\]\)/.a({cpu_a[5], 1'"'"'b0, cpu_a[3:0]})/'
m tia_a0_inv          's/\.a\(cpu_a\[5:0\]\)/.a({cpu_a[5:1], ~cpu_a[0]})/'
m tia_din_b43         's/\.d_in\(cpu_d\), \.d_out\(tia_d\)/.d_in({cpu_d[7:5], cpu_d[3], cpu_d[4], cpu_d[2:0]}), .d_out(tia_d)/'
m tia_din_b0          's/\.d_in\(cpu_d\), \.d_out\(tia_d\)/.d_in({cpu_d[7:1], 1'"'"'b1}), .d_out(tia_d)/'
m tia_din_b63         's/\.d_in\(cpu_d\), \.d_out\(tia_d\)/.d_in({cpu_d[7], cpu_d[3], cpu_d[5:4], cpu_d[6], cpu_d[2:0]}), .d_out(tia_d)/'
m tia_din_b7_inv      's/\.d_in\(cpu_d\), \.d_out\(tia_d\)/.d_in({~cpu_d[7], cpu_d[6:0]}), .d_out(tia_d)/'
m cart_a_no_a11       's/assign cart_a = cpu_a\[11:0\];/assign cart_a = {1'"'"'b0, cpu_a[10:0]};/'
m cart_a_swap_lo      's/assign cart_a = cpu_a\[11:0\];/assign cart_a = {cpu_a[11:2], cpu_a[0], cpu_a[1]};/'
m swcha_bit_swap      's/\) & swcha_in;/) \& {swcha_in[6], swcha_in[7], swcha_in[5:0]};/'
m swchb_inverted      's/\) & swchb_in;/) \& ~swchb_in;/'
fi
[ $bad = 0 ] && echo "board mutants: ALL KILLED" | tee -a "$L" || echo "board mutants: SOME SURVIVED OR DID NOT APPLY" | tee -a "$L"
exit $bad
