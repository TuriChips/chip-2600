#!/usr/bin/env bash
# Testbench self-check: the T1-T5 benches on a scratch model written from the spec (poly.v, regs.v here, not the RTL),
# then on mutants of it. The unmutated model must PASS, every mutant must FAIL. Log: logs/tia-tb-selfcheck.log.
set -u
cd "$(git rev-parse --show-toplevel)"; D=tests/tia/selfcheck; M=$(mktemp -d); L=logs/tia-tb-selfcheck.log; : > $L; rc=0
one() { t=$1; f=$2; iverilog -g2012 -o $M/m.vvp tb/tia/tb_$t.sv $f 2>>$L && vvp -n $M/m.vvp | grep -E '^(PASS|FAIL:)'; }
echo "unmutated poly model: $(one poly $D/poly.v)" | tee -a $L
echo "unmutated cx model: $(one cx $D/cx.v)" | tee -a $L
echo "unmutated pf model: $(one pf $D/pf.v)" | tee -a $L
echo "unmutated regs model: $(one regs $D/regs.v)" | tee -a $L
echo "unmutated mbgfx model: $(one mbgfx $D/mbgfx.v)" | tee -a $L
echo "unmutated prio model: $(one prio $D/prio.v)" | tee -a $L
echo "unmutated objpos model: $(one objpos $D/objpos.v)" | tee -a $L
echo "unmutated pgfx model: $(one pgfx "$D/pgfx.v $D/regs.v")" | tee -a $L
mut() { n=$1; t=$2; f=$3; sed "$4" $D/$f > $M/$f; cmp -s $D/$f $M/$f && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one $t $M/$f); echo "mutant $n: $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
Q="'"
mut "GRP0 write also copies ENABL new to old" regs regs.v 's/27: begin grp0_new<=d; grp1_old<=grp1_new; end/27: begin grp0_new<=d; grp1_old<=grp1_new; enabl_old<=enabl_new; end/'
mut "GRP1 write forgets GRP0 old" regs regs.v 's/grp0_old<=grp0_new; enabl_old/enabl_old/'
mut "HMCLR leaves HMBL" regs regs.v 's/hmm1<=0;hmbl<=0; end 44/hmm1<=0; end 44/'
mut "\$2D acts as HMOVE" regs regs.v 's/default: ;/45: hmove_s<=1; default: ;/'
mut "COLUBK stores D7-D2 only" regs regs.v "s/9: colubk<=d\[7:1\]/9: colubk<={d[7:2],1${Q}b0}/"
mut "VDELBL stores D1" regs regs.v 's/39: vdelbl<=d\[0\]/39: vdelbl<=d[1]/'
mut "rst does not clear GRP1 old" regs regs.v 's/grp1_new<=0;grp1_old<=0;/grp1_new<=0;/'
mut "RESP0 strobe two clk wide" regs regs.v "s/always @(posedge clk) begin/reg p = 0; initial resp0_s = 0; always @(posedge clk) begin p <= resp0_s \&\& !p;/; s/cxclr_s} <= 0;/cxclr_s} <= 0; resp0_s <= resp0_s \&\& !p;/"
mut "poly taps Q4,Q6" poly poly.v 's/~(q\[4\]^q\[5\])/~(q[3]^q[5])/'
mut "poly rst loses to step" poly poly.v 's/if (rst) q <= 0; else if (step)/if (step) q <= {q[4:0], ~(q[4]^q[5])}; else if (rst)/'
mut "poly ignores step=0" poly poly.v 's/else if (step) q/else q/'
mut "hdec LRHB wrong state" poly poly.v "s/lrhb=q==S(6${Q}b010111)/lrhb=q==S(6${Q}b010110)/"
mut "objdec c7 wrong" poly poly.v "s/c7 = q==S(6${Q}b101111)/c7 = q==S(6${Q}b101110)/"
mut "cx ignores VBLANK D1" cx cx.v 's/en \&\& !vblank/en/'
mut "cx set on en=0" cx cx.v 's/else if (en \&\& !vblank)/else if (!vblank)/'
mut "cx set wins over CXCLR" cx cx.v 's/if (rst||cxclr) cx<=0; else if (en \&\& !vblank) cx<=cx|s;/if (en \&\& !vblank) cx<=cx|s; else if (rst||cxclr) cx<=0;/'
mut "cx pair M1.P0 and M1.P1 swapped" cx cx.v 's/m1\&p0, m1\&p1,/m1\&p1, m1\&p0,/'
mut "cx P1.BL wired as P1.PF" cx cx.v 's/p1\&pf, p1\&bl,/p1\&pf, p1\&pf,/'
mut "cx CXCLR does not clear M0.M1" cx cx.v 's/if (rst||cxclr) cx<=0;/if (rst||cxclr) cx<={cx[14:1],1\x27b0}|(cx\&15\x27h0001\&{15{cxclr}});/'
mut "inpt I3 not forced by D7" cx cx.v 's/vblank\[2\] ? 4.b0 : inpt_pin\[3:0\]/vblank[2] ? {inpt_pin[3],3\x27b0} : inpt_pin[3:0]/'
mut "inpt I4 forced by D7" cx cx.v 's/assign inpt\[5:4\] = vblank\[1\] ? l \& inpt_pin\[5:4\] : inpt_pin\[5:4\];/assign inpt[5:4] = (vblank[1] ? l \& inpt_pin[5:4] : inpt_pin[5:4]) \& {2\x27b1,~vblank[2]};/'
mut "inpt latch not reset by D6=0" cx cx.v 's/if (rst || !vblank\[1\]) l<=2.b11; else/if (rst) l<=2\x27b11; else/'
mut "inpt latch transparent (no hold)" cx cx.v 's/l <= l \& inpt_pin\[5:4\]/l <= inpt_pin[5:4]/'
mut "inpt latch shared between I4 and I5" cx cx.v 's/l <= l \& inpt_pin\[5:4\]/l <= {2{l[0]\&l[1]\&inpt_pin[4]\&inpt_pin[5]}}/'
mut "rd CXBLPF not driven on D7" cx cx.v 's/6: begin d_out={cx\[2\],1.b0}; d_oe=2;/6: begin d_out={cx[2],1\x27b0}; d_oe=0;/'
mut "rd INPT also drives D6" cx cx.v 's/d_out={inpt\[a-8\],1.b0}; d_oe=2;/d_out={inpt[a-8],1\x27b0}; d_oe=3;/'
mut "rd \$E drives" cx cx.v 's/default: ;/14: d_oe=2;\n   default: ;/'
mut "rd CXM1FB D6 reads CXM0FB D6" cx cx.v 's/d_oe=3; end$/d_oe=3; if (a==5) d_out[0]=cx[5]; end/'
mut "rd INPT3 reads INPT2" cx cx.v 's/inpt\[a-8\]/inpt[(a==11)?2:a-8]/'
mut "pf PF0 bit order reversed" pf pf.v 's/pf0\[3\],pf0\[2\],pf0\[1\],pf0\[0\]}/pf0[0],pf0[1],pf0[2],pf0[3]}/'
mut "pf PF1 bit order not reversed" pf pf.v 's/pf1\[0\],pf1\[1\],pf1\[2\],pf1\[3\],pf1\[4\],pf1\[5\],pf1\[6\],pf1\[7\]/pf1[7],pf1[6],pf1[5],pf1[4],pf1[3],pf1[2],pf1[1],pf1[0]/'
mut "pf PF2 bit order reversed" pf pf.v 's/pf2\[7\],pf2\[6\],pf2\[5\],pf2\[4\],pf2\[3\],pf2\[2\],pf2\[1\],pf2\[0\],/pf2[0],pf2[1],pf2[2],pf2[3],pf2[4],pf2[5],pf2[6],pf2[7],/'
mut "pf reflect ignored" pf pf.v 's/right\&\&pf_ref/1\x27b0/'
mut "pf reflect on the left half" pf pf.v 's/right\&\&pf_ref/pf_ref/'
mut "pf reflect on mirror of bits (18-i)" pf pf.v "s/5'd19-i/5'd18-i/"
mut "pf start ignored" pf pf.v 's/if (rst||start) i<=0;/if (rst) i<=0;/'
mut "pf rst ignored" pf pf.v 's/if (rst||start) i<=0;/if (start) i<=0;/'
mut "pf advances without step" pf pf.v 's/else if (step) i/else i/'
mut "pf advances every 2 steps" pf pf.v 's/else if (step) i<=(i==19)?19:i+1;/else if (step) i<=(i>=18)?19:i+2;/'
mutp() { n=$1; sed "$2" $D/pgfx.v > $M/pgfx.v; cmp -s $D/pgfx.v $M/pgfx.v && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one pgfx "$M/pgfx.v $D/regs.v"); echo "mutant $n: $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
mutp "pgfx ignores vdel (always new)" 's/vdel ? grp_old : grp_new/grp_new/'
mutp "pgfx vdel inverted" 's/vdel ? grp_old : grp_new/vdel ? grp_new : grp_old/'
mutp "pgfx always old" 's/vdel ? grp_old : grp_new/grp_old/'
mutp "pgfx refl ignored (D7 first)" 's/rq ? o_i : 3.d7 - o_i/3\x27d7 - o_i/'
mutp "pgfx refl ignored (D0 first)" 's/rq ? o_i : 3.d7 - o_i/o_i/'
mutp "pgfx refl inverted" 's/rq ? o_i : 3.d7 - o_i/rq ? 3\x27d7 - o_i : o_i/'
mutp "pgfx 101 is 1 clk" 's/nusiz==3.b101 ? 2.d1/nusiz==3\x27b101 ? 2\x27d0/'
mutp "pgfx 101 is 4 clk" 's/nusiz==3.b101 ? 2.d1/nusiz==3\x27b101 ? 2\x27d3/'
mutp "pgfx 111 is 2 clk" 's/nusiz==3.b111 ? 2.d3/nusiz==3\x27b111 ? 2\x27d1/'
mutp "pgfx 111 is 1 clk" 's/nusiz==3.b111 ? 2.d3/nusiz==3\x27b111 ? 2\x27d0/'
mutp "pgfx 110 is 2 clk" 's/: 2.d0;/: nusiz==3\x27b110 ? 2\x27d1 : 2\x27d0;/'
mutp "pgfx 100 is 2 clk" 's/: 2.d0;/: nusiz==3\x27b100 ? 2\x27d1 : 2\x27d0;/'
mutp "pgfx 001 is 2 clk" 's/: 2.d0;/: nusiz==3\x27b001 ? 2\x27d1 : 2\x27d0;/'
mutp "pgfx 011 is 4 clk" 's/: 2.d0;/: nusiz==3\x27b011 ? 2\x27d3 : 2\x27d0;/'
mutp "pgfx 010 is 2 clk" 's/: 2.d0;/: nusiz==3\x27b010 ? 2\x27d1 : 2\x27d0;/'
mutp "pgfx 101 starts without the extra advance" 's/wire strch = nusiz==3.b101 || nusiz==3.b111;/wire strch = nusiz==3\x27b111;/'
mutp "pgfx 111 starts without the extra advance" 's/wire strch = nusiz==3.b101 || nusiz==3.b111;/wire strch = nusiz==3\x27b101;/'
mutp "pgfx NUSIZ latched at the start (not live)" 's/wire \[1:0\] last = /reg [2:0] nl; always @(posedge clk) if (cc \&\& adv1 \&\& stA) nl <= nusiz; wire [1:0] last = nl==3\x27b111 ? 2\x27d3 : nl==3\x27b101 ? 2\x27d1 : 2\x27d0; wire [1:0] last_x = /'
mutp "pgfx advance applied at once (no one-update latency)" 's/la<=adv1; ls<=stA;/la<=0; ls<=0;/; s/if (la) begin/if (cc ? adv1 : la) begin/; s/else if (ls) begin/else if (cc ? stA : ls) begin/'
mutp "pgfx draws without start" 's/if (rst) begin act<=0;/if (rst) begin act<=1;/'
mutp "pgfx scan loops after bit 7" 's/if (n_i == 7) n_act = 0;//'
mutp "pgfx stops after bit 6" 's/if (n_i == 7) n_act = 0;/if (n_i == 6) n_act = 0;/'
mutp "pgfx start ignored while drawing" 's/else if (ls) begin/else if (ls \&\& !n_act) begin/'
mutp "pgfx restart keeps the bit index" 's/else begin n_act = 1; n_i = 0; n_sub = 0; end end/else begin n_act = 1; n_sub = 0; end end/'
mutp "pgfx stretched restart keeps the clock count" 's/if (n_pend) begin n_pend = 0; n_act = 1; n_i = 0; n_sub = 0; end/if (n_pend) begin n_pend = 0; n_act = 1; n_i = 0; end/'
mutp "pgfx step does not advance (steps ignored)" 's/else if (n_act) begin/else if (n_act \&\& 0) begin/'
mutp "pgfx rst ignored" 's/if (rst) begin act<=0; pend<=0;/if (rst) begin pend<=0;/'
mutr() { n=$1; sed "$2" $D/regs.v > $M/regs.v; cmp -s $D/regs.v $M/regs.v && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one pgfx "$D/pgfx.v $M/regs.v"); echo "mutant $n: $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
mutr "pgfx e2e: GRP0 write forgets P1 old" 's/27: begin grp0_new<=d; grp1_old<=grp1_new; end/27: grp0_new<=d;/'
mutr "pgfx e2e: GRP1 write forgets P0 old" 's/grp0_old<=grp0_new; enabl_old/enabl_old/'
mutr "pgfx e2e: GRP0 write copies P0 new to old" 's/27: begin grp0_new<=d; grp1_old<=grp1_new; end/27: begin grp0_new<=d; grp1_old<=grp1_new; grp0_old<=grp0_new; end/'
mutr "pgfx e2e: NUSIZ stores D5-D4 in the width bits" 's/4: nusiz0<={d\[5\],d\[4\],d\[2:0\]};/4: nusiz0<={d[2:0],d[5],d[4]};/'
mutm() { n=$1; sed "$2" $D/mbgfx.v > $M/mbgfx.v; cmp -s $D/mbgfx.v $M/mbgfx.v && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one mbgfx $M/mbgfx.v); echo "mutant $n: $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
mutm "mbgfx width 1,1,2,4" 's/4.d1 << size;/(size==0) ? 4\x27d1 : (4\x27d1 << (size-1));/'
mutm "mbgfx restart keeps the step count" 's/if (st) begin a = 1; c = 0; end/if (st) begin a = 1; end/'
mutm "mbgfx en ignored" 's/ \& en \& ~lock/ \& ~lock/'
mutm "mbgfx lock inverted" 's/ \& en \& ~lock/ \& en \& lock/'
mutm "mbgfx step wins over start" 's/if (st) begin a = 1; c = 0; end/if (st \&\& !a) begin a = 1; c = 0; end/'
mutm "mbgfx 8-wide loses first clock" 's/gfx <= act \& (n < w)/gfx <= act \& (n < w) \& ~(n==0 \&\& size==3)/'
mutm "mbgfx rst ignored" 's/if (rst) begin act<=0; n<=0; gfx<=0; end/if (rst) begin n<=0; gfx<=0; end/'
mutm "mbgfx width latched at start" "s/wire \[3:0\] w = 4'd1 << size;/reg [3:0] w; always @(posedge clk) if (cc \&\& adv1 \&\& stA) w <= 4'd1<<size;/"
mutm "mbgfx window closes at k=6" 's/if (c == 7) a = 0;/if (c == 6) a = 0;/'
mutm "mbgfx counts clocks, not advances" 's/if (adv1) ap(stA);/ap(adv1 ? stA : 1\x27b0);/'
mutm "mbgfx en latched at start" 's/wire \[3:0\] w = /reg el; always @(posedge clk) if (cc \&\& adv1 \&\& stA) el<=en; wire [3:0] w = /; s/ \& en \& ~lock/ \& el \& ~lock/'
mutm "mbgfx adv1 ignored" 's/if (adv1) ap(stA);/if (adv1 \&\& 0) ap(stA);/'
mutq() { n=$1; sed "$2" $D/prio.v > $M/prio.v; cmp -s $D/prio.v $M/prio.v && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one prio $M/prio.v); echo "mutant $n: $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
mutq "prio P1 above P0" 's/o0 ? colup0 : o1 ? colup1 : ob ? pfc : colubk/o1 ? colup1 : o0 ? colup0 : ob ? pfc : colubk/'
mutq "prio PF above players when PFP = 0" 's/(pfp \& ob) ? pfc : (o0 ? colup0 : o1 ? colup1 : ob ? pfc : colubk)/ob ? pfc : o0 ? colup0 : o1 ? colup1 : colubk/'
mutq "prio PFP ignored" 's/(pfp \& ob) ?/1\x27b0 ?/'
mutq "prio PFP: PF above only BL (ball stays below players)" 's/(pfp \& ob) ?/(pfp \& pf) ?/'
mutq "prio missile colour from COLUP1 (M0)" 's/o0 = p0|m0/o0 = p0/; s/o1 = p1|m1/o1 = p1|m1|m0/'
mutq "prio M1 uses COLUP0" 's/o0 = p0|m0|g0, o1 = p1|m1|g1/o0 = p0|m0|m1|g0, o1 = p1|g1/'
mutq "prio BL ignored" 's/ob = pf|bl/ob = pf/'
mutq "prio PF ignored" 's/ob = pf|bl/ob = bl/'
mutq "prio SCORE ignored" 's/g0 = score/g0 = 1\x27b0 \& score/; s/g1 = score/g1 = 1\x27b0 \& score/'
mutq "prio SCORE halves swapped" 's/g0 = score \& pf \& ~right, g1 = score \& pf \& right/g0 = score \& pf \& right, g1 = score \& pf \& ~right/'
mutq "prio SCORE takes COLUP0 on both halves" 's/g0 = score \& pf \& ~right/g0 = score \& pf/; s/g1 = score \& pf \& right/g1 = 1\x27b0/'
mutq "prio SCORE PF below P1/M1 in left half (stale T9)" 's/g0 = score \& pf \& ~right, g1 = score \& pf \& right/g0 = 1\x27b0, g1 = score \& pf/'
mutq "prio SCORE: BL also takes the SCORE colour" 's/g0 = score \& pf \& ~right, g1 = score \& pf \& right/g0 = score \& ob0 \& ~right, g1 = score \& ob0 \& right/; s/wire o0/wire ob0 = pf|bl; wire o0/'
mutq "prio SCORE overrides PFP" 's/(pfp \& ob) ?/(pfp \& ob \& ~score) ?/'
mutq "prio blk ignored" 's/assign {col, lum} = blk ? 7\x27d0 : c/assign {col, lum} = c/'
mutq "prio blk zeroes lum only" 's/blk ? 7\x27d0 : c/blk ? {c[6:3],3\x27d0} : c/'
mutq "prio blk zeroes col only" 's/blk ? 7\x27d0 : c/blk ? {4\x27d0,c[2:0]} : c/'
mutq "prio blk shows BK instead of 0" 's/blk ? 7\x27d0 : c/blk ? colubk : c/'
mutq "prio lum and col swapped" 's/assign {col, lum} = /assign {lum, col} = /'
mutq "prio lum from D4-D2" 's/assign {col, lum} = blk ? 7\x27d0 : c;/assign {col, lum} = blk ? 7\x27d0 : {c[6:3], c[3:1]};/'
mutq "prio BK colour from COLUPF" 's/ob ? pfc : colubk)/ob ? pfc : colupf)/'
mutz() { n=$1; sed "$2" $D/objpos.v > $M/objpos.v; cmp -s $D/objpos.v $M/objpos.v && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one objpos $M/objpos.v); echo "mutant $n: $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
mutz "objpos feedback XOR" 's/~(qr\[4\]^qr\[5\])/(qr[4]^qr[5])/'
mutz "objpos feedback taps Q4,Q6" 's/~(qr\[4\]^qr\[5\])/~(qr[3]^qr[5])/'
mutz "objpos wrap does not clear" 's/(step&(w|e))/(step\&e)/'
mutz "objpos ERR does not clear" 's/(step&(w|e))/(step\&w)/'
mutz "objpos wrap at 38" "s/w = r==6'b101101/w = r==6'b100110/"
mutz "objpos ERR clears without step" 's/(step&(w|e))/((step\&w)|e)/'
mutz "objpos res ignored" 's/if (rst|res) begin/if (rst) begin/'
mutz "objpos rst ignored" 's/if (rst|res) begin/if (res) begin/'
mutz "objpos step ignored" 's/else if (step) qr/else qr/'
mutz "objpos start_main off" 's/assign start_main = w/assign start_main = 1\x27b0/'
mutz "objpos start_main on c3" 's/assign start_main = w/assign start_main = w|a3/'
mutz "objpos c3 decode wrong" "s/a3 = r==6'b111000/a3 = r==6'b111100/"
mutz "objpos c7 decode wrong" "s/a7 = r==6'b101111/a7 = r==6'b101110/"
mutz "objpos c15 decode wrong" "s/a15 = r==6'b111001/a15 = r==6'b111011/"
mutz "objpos 001 copy missing" 's/(nusiz==1|nusiz==3)/(nusiz==3)/'
mutz "objpos 010 enables +16" 's/(nusiz==1|nusiz==3)/(nusiz==1|nusiz==2|nusiz==3)/'
mutz "objpos 011 lacks +32" 's/(nusiz==2|nusiz==3|nusiz==6)/(nusiz==2|nusiz==6)/'
mutz "objpos 100 lacks +64" 's/(nusiz==4|nusiz==6)/(nusiz==6)/'
mutz "objpos 110 lacks +64" 's/(nusiz==4|nusiz==6)/(nusiz==4)/'
mutz "objpos 110 lacks +32" 's/(nusiz==2|nusiz==3|nusiz==6)/(nusiz==2|nusiz==3)/'
mutz "objpos 101 copies (+16)" 's/(nusiz==1|nusiz==3)/(nusiz==1|nusiz==3|nusiz==5)/'
mutz "objpos 111 copies (+64)" 's/(nusiz==4|nusiz==6)/(nusiz==4|nusiz==6|nusiz==7)/'
mutz "objpos 000 copies (+32)" 's/(nusiz==2|nusiz==3|nusiz==6)/(nusiz==0|nusiz==2|nusiz==3|nusiz==6)/'
mutz "objpos ERR has start_copy" 's/assign start_copy = /assign start_copy = (e\&nusiz==3) | /'
mutz "objpos counter steps every advance (ring /1)" 's/wire step = sum\[2\];/wire step = |adv;/'
mutz "objpos pulse+MOTCK carries 1 advance" "s/(motck\&ec) ? 2'd2/(motck\&ec) ? 2'd1/"
mutz "objpos no 0 in the update after a pulse" 's/skip <= motck&ec&!skip;/skip <= 1\x27b0;/'
mutz "objpos HBLANK pulse ignored" "s/(motck|ec) ? 2'd1/motck ? 2'd1/"
mutz "objpos HBLANK counts without pulse" "s/: 2'd0;\$/: 2'd0;/; s/(motck|ec) ? 2'd1 : 2'd0/1'b1 ? 2'd1 : 2'd0/"
mutz "objpos reset does not clear ring" 's/qr<=0; ring<=0; skip<=0; hold<=1;/qr<=0; skip<=0; hold<=1;/'
mutz "objpos RES advance not lost (no hold)" 's/skip<=0; hold<=1; end/skip<=0; hold<=0; end/'
mutz "objpos hold released by HBLANK pulse" 's/else if (hold \& motck)/else if (hold \& (motck|ec))/'
rm -rf $M; exit $rc
