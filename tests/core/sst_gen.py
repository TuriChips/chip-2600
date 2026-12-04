#!/usr/bin/env python3
"""Fetch SingleStepTests 65x02 (MIT, (c) Thomas Harte et al; pinned commit, sha256-checked, never committed: rule 9) into <cache>/json
and convert opcode files to the flat text the testbench reads (<cache>/txt/<xx>.txt). Usage: sst_gen.py <cache> <op,op,...> [n]
One line per test: pc s a x y p fpc fs fa fx fy fp ncyc nram {addr val rw}*ncyc {addr val}*nram   (all hex; rw 1 = read).
$AB (LXA #imm): only tests whose operand is $00 are kept (spec D6: other operands unspecified)."""
import hashlib, json, os, subprocess, sys
COMMIT = "2f6980a2d95757486c7bee24355c360e40e2a224"
URL = f"https://raw.githubusercontent.com/SingleStepTests/65x02/{COMMIT}/6502/v1/{{}}.json"
here = os.path.dirname(os.path.abspath(__file__))
cache, ops = sys.argv[1], sys.argv[2].split(","); n = int(sys.argv[3]) if len(sys.argv) > 3 else 10000
sha = dict(l.split()[::-1] for l in open(os.path.join(here, "sst_sha256.txt")) if l.strip() and not l.startswith("#"))
os.makedirs(cache + "/json", exist_ok=True); os.makedirs(cache + "/txt", exist_ok=True)
for op in ops:
    p = f"{cache}/json/{op}.json"
    if not os.path.exists(p):
        subprocess.run(["curl", "-sfL", "-o", p + ".part", URL.format(op)], check=True); os.replace(p + ".part", p)
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()
    if op in sha and sha[op] != h: sys.exit(f"sha256 mismatch for {op}.json: {h}")
    if op not in sha: print(f"sst_sha256.txt: {h}  {op}", file=sys.stderr)
    tests = json.load(open(p))
    if op == "ab": tests = [t for t in tests if dict(map(tuple, t["initial"]["ram"])).get((t["initial"]["pc"] + 1) & 0xFFFF) == 0]
    with open(f"{cache}/txt/{op}.txt", "w") as o:
        for t in tests[:n]:
            i, f = t["initial"], t["final"]
            r = [i["pc"], i["s"], i["a"], i["x"], i["y"], i["p"], f["pc"], f["s"], f["a"], f["x"], f["y"], f["p"], len(t["cycles"]), len(i["ram"])]
            for a, v, rw in t["cycles"]: r += [a, v, 1 if rw == "read" else 0]
            for a, v in i["ram"]: r += [a, v]
            o.write(" ".join("%x" % x for x in r) + "\n")
    print(f"{op}: {min(len(tests), n)} tests")
