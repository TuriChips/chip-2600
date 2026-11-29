"""tia_prio reference model (chip-2600#73, #79), written from spec 6.9 gate-level encoder (turichips#73). Not derived from the RTL.

prio(p0,m0,p1,m1,pf,bl,score,pfp,right,blk,colup0,colup1,colupf,colubk) -> (lum, col)
  colour registers are 7 bits (D7-D1); lum = D3-D1 = low 3 bits, col = D7-D4 = high 4 bits.
  G0 = PF.SCORE.~right, G1 = PF.SCORE.right      (the ball does not enter G0/G1)
  PP = (PF+BL).PFP
  SelP0 = ~PP.(P0+M0+G0);  SelP1 = ~PP.~SelP0.(P1+M1+G1);  SelPF = ~SelP0.~SelP1.(PF+BL);  else BK.  blk -> 0, 0.
Every input combination is settled (no unsettled() any more).
"""


def prio(p0, m0, p1, m1, pf, bl, score, pfp, right, blk, colup0, colup1, colupf, colubk):
    if blk:
        return 0, 0
    g0 = pf and score and not right
    g1 = pf and score and right
    pp = (pf or bl) and pfp
    sel_p0 = (not pp) and (p0 or m0 or g0)
    sel_p1 = (not pp) and (not sel_p0) and (p1 or m1 or g1)
    sel_pf = (not sel_p0) and (not sel_p1) and (pf or bl)
    sel = colup0 if sel_p0 else colup1 if sel_p1 else colupf if sel_pf else colubk
    return sel & 7, (sel >> 3) & 15
