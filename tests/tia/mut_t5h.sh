#!/usr/bin/env bash
# T5H mutant self-check (chip-2600#457): the pre-#449 copy-enable read of rtl/datapath/tia_objpos.v (advance 2 reads NUSIZ of the previous update when there is no
# visible strobe) must make `tb_top +t5h_only` FAIL. Not part of run_tia.sh. About 1 minute per mutant.  Log: logs/tia-t5h-mutants.log
set -u
cd "$(git rev-parse --show-toplevel)"; mkdir -p build/mut logs; L=logs/tia-t5h-mutants.log; : > "$L"; rc=0
f=rtl/datapath/tia_objpos.v; cp $f build/mut/tia_objpos.v
python3 - <<'PY'
p = "build/mut/tia_objpos.v"; s = open(p).read()
a = "if (|ev_copy(q1)) c2[sd] = 1'b1;\n                jm[sd] = ev_main(q1); jc[sd] = |ev_copy(q1); jB[sd] = |ev_copy(q1); kB = ev_copy(q1);"
b = "if (off ? |ev_copy(q1) : en_t(ev_copy(q1), nusiz)) c2[sd] = 1'b1;\n                jm[sd] = ev_main(q1); jc[sd] = off ? |ev_copy(q1) : en_t(ev_copy(q1), nusiz); jB[sd] = off & |ev_copy(q1); kB = off ? ev_copy(q1) : 3'd0;"
assert a in s; open(p, "w").write(s.replace(a, b))
PY
files=$(grep -v '^#' rtl/files.f | grep -v -e m6532 -e '^rtl/top.v$' | sed "s#^$f\$#build/mut/tia_objpos.v#")
iverilog -g2012 -o build/mut/t5h_pre449.vvp tb/tia/tb_top.sv $files >>"$L" 2>&1 || { echo "pre449: COMPILE FAIL" | tee -a "$L"; exit 1; }
out=$(vvp -n build/mut/t5h_pre449.vvp +t5h_only | grep -E 'T5H merged|^FAIL: T5H|^PASS|^FAIL: [0-9]' | cut -c1-120)
echo "== pre449" >>"$L"; echo "$out" >>"$L"
if echo "$out" | grep -q '^PASS'; then echo "pre449: SURVIVED (bad)" | tee -a "$L"; rc=1; else echo "pre449: killed" | tee -a "$L"; fi
exit $rc
