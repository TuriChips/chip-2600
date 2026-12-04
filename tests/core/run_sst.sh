#!/usr/bin/env bash
# SingleStepTests 65x02 cross-check of rtl/cpu (spec §9 item 2: a cross-check, not acceptance). Usage: heavy tests/core/run_sst.sh [-n tests-per-opcode] [op ...]
# Default ops: the 151 documented opcodes (spec §6.0) plus $04 and $AB (spec D6; $AB only with operand $00). Skipped, not failed: every other
# undocumented opcode (D3/D6 leave them out of scope). Vectors: SingleStepTests/65x02 (MIT), pinned commit and sha256 in sst_gen.py / sst_sha256.txt,
# fetched into build/sst (never committed). One log line per opcode, summary line, exit 1 on any difference.
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build logs
n=10000; [ "${1:-}" = "-n" ] && { n=$2; shift 2; }
ops="$*"
if [ -z "$ops" ]; then
  ops=$(python3 -I -c "
import sys; sys.dont_write_bytecode=True; sys.path.insert(0,'tests/core'); import asm6502 as A
print(' '.join(sorted({'%02x'%v for v in A.OPS.values()} | {'04','ab'})))")
fi
python3 -I tests/core/sst_gen.py build/sst "$(echo $ops | tr ' ' ',')" "$n" >/dev/null || exit 2
iverilog -g2012 -o build/sst.vvp tb/cpu/tb_sst.sv rtl/cpu/*.v || exit 2
echo "# rtl/cpu at $(git rev-parse --short HEAD), vectors SingleStepTests/65x02 2f6980a, up to $n tests per opcode"
bad=0; tot=0; nops=0
for op in $ops; do
  r=$(vvp -n build/sst.vvp +VEC=build/sst/txt/$op.txt | tr '\n' ' '); nops=$((nops+1))
  echo "op $op: $r"; case "$r" in *PASS*) ;; *) bad=$((bad+1));; esac
  t=$(echo "$r" | sed -n 's/.*tests=\([0-9]*\).*/\1/p'); tot=$((tot+${t:-0}))
done
echo "sst-rtl: $nops opcodes, $tot tests, $bad opcodes with differences"; [ $bad -eq 0 ]
