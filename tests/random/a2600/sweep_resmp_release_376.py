#!/usr/bin/env python3
"""Scratch sweep for chip-2600#376/#387 (Beru): M0 locked from line 2, released on line 3 at every phase around the lock window, P0 x HMP0, NUSIZ args; model vs rtl, by d = (3*key_c - 65) - n (true d = d - 3).  Not CI.  python3 sweep_resmp_release_376.py 0 5 7"""
import sys, collections
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_inflight_res as I, run_tia as R
vvp=R.build(I.ROOT)
nzs=[int(a) for a in sys.argv[1:]] or [0]
cnt=collections.Counter(); tot=collections.Counter(); ex={}
for nz in nzs:
  off={0:4,5:6,7:10}[nz]
  for hm in (0,0xF0,0xE0,0x70):
    for c1 in range(23,76,4):
      base={1:(0x06,0xFE),2:(0x09,0),3:(0x04,nz),4:(0x1D,2),76+23:(0x10,0)}
      base={1:(0x06,0xFE),2:(0x09,0),3:(0x04,nz),4:(0x1D,2),76+c1:(0x10,0),76+20:(0x20,hm),152+4:(0x2A,0)}
      p=dict(base); p[5]=(0x1B,0x80)
      st,mod=I.run(p,4); F=I.line_start(mod,3); xs=[x for x in range(160) if I.px(mod,F,0)[x]]
      if len(xs)<2: continue
      x0=max(xs)
      if nz: x0=xs[-1]  # approx first lit pixel of P
      x0=[x for x in xs if x>2][0] if [x for x in xs if x>2] else xs[-1]
      n=x0+off-2
      for c in range(10,76):
        d=3*c-65-n
        if not -4<=d<=8: continue
        w=dict(base); w[5]=(0x28,2); w[228+c]=(0x28,0)
        st,mod=I.run(w,5); r=R.sim(vvp,st,"b387s")
        F=I.line_start(mod,3); m=I.px(mod,F,0); rr=I.px(r,F,1)
        tot[d]+=1
        if m!=rr:
          cnt[d]+=1; ex.setdefault(d,(nz,hm,c1,c,[x for x in range(160) if m[x]],[x for x in range(160) if rr[x]],x0))
for d in sorted(tot): print(d,cnt[d],tot[d],ex.get(d))
