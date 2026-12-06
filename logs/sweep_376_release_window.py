import sys; sys.path.insert(0,'tests/random/a2600'); sys.path.insert(0,'ref')
import run_inflight_res as I, run_tia as R
vvp=R.build('.')
tot=bad=0
cases=[(50,0xF0,53),(50,0xF0,54)]
for c1 in range(23,76,6):
  for hm in (0,0xF0,0xE0):
    for rel in range(c1+0,76,1) if False else range(40,70,2):
      cases.append((c1,hm,rel))
for c1,hm,rel in cases:
    w={1:(0x06,0xFE),2:(0x04,0),3:(0x1D,2),4:(0x28,2),5:(0x02,0),76+c1:(0x10,0),76+c1+2:(0x20,hm),152+4:(0x2A,0),228+rel:(0x28,0)}
    w={1:(0x06,0xFE),2:(0x04,0),3:(0x1D,2),4:(0x28,2),76+c1:(0x10,0),152+2:(0x20,hm),152+4:(0x2A,0),228+rel:(0x28,0)}
    stim,mod=I.run(w,6); r=R.sim(vvp,stim,"s")
    for L in (3,4):
        F=I.line_start(mod,L); tot+=1; lit=globals().get("lit",0)+(any(I.px(mod,F,0))); globals()["lit"]=lit
        if I.px(mod,F,0)!=I.px(r,F,1): bad+=1; print("DIFF",c1,hex(hm),rel)
print(lit,"lit;",tot,"cases",bad,"diffs")
