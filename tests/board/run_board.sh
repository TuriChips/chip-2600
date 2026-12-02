#!/usr/bin/env bash
# S1 board tests (spec 8.1, 8.2), chip-2600#148.  Usage: tests/board/run_board.sh [mock|rtl] [extra vvp plusargs]
#   rtl  (default when rtl/top.v exists): the real `a2600` = rtl/top.v + the files in rtl/files.f
#   mock: tb/board/mock_a2600.sv (a stand-in written from the spec; only shows that the bench itself works)
# Log: logs/board-<dut>.log.  Exit 1 on any failure.  Icarus.
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build logs
dut=${1:-}; [ -n "$dut" ] && shift
[ -z "$dut" ] && { [ -f rtl/top.v ] && dut=rtl || dut=mock; }
L=logs/board-$dut.log
if [ "$dut" = mock ]; then
  src="tb/board/mock_a2600.sv rtl/cpu/m6502.v rtl/cpu/m6502_alu.v rtl/cpu/m6502_control.v rtl/cpu/m6502_decode.v rtl/cpu/m6502_plan.v rtl/cpu/m6502_regs.v rtl/cpu/m6502_timing.v rtl/datapath/m6532.v"
else
  src="rtl/top.v $(grep -v '^#' rtl/files.f | grep -v '^$' | grep -v 'rtl/top.v' | tr '\n' ' ')"
fi
iverilog -g2012 -o build/board_$dut.vvp tb/board/tb_board.sv $src >"$L" 2>&1 || { echo "board($dut): COMPILE FAIL (see $L)"; exit 1; }
vvp -n build/board_$dut.vvp "$@" 2>&1 | grep -v finish >>"$L"
echo "DUT: $dut" >>"$L"
grep -E '^(PASS|FAIL:)' "$L" | tail -3; grep -q '^PASS' "$L"
