#!/usr/bin/env bash
# T10 bench self-check: tb/tia/tb_audio.sv on the scratch model audio.v (written from spec 6.10, not the RTL), then on mutants.
# The unmutated model must PASS, every mutant must FAIL. Slow (about 8 minutes): run it as `heavy tests/tia/selfcheck/run_audio.sh`.
# MUTANTS_ONLY=1 skips the unmutated run (its log is then logs/tia-tb-audio-selfcheck-mutants.log). Log: logs/tia-tb-audio-selfcheck.log.
set -u
cd "$(git rev-parse --show-toplevel)"; D=tests/tia/selfcheck; M=$(mktemp -d); L=logs/tia-tb-audio-selfcheck.log; : > ${L}; [ -n "${MUTANTS_ONLY:-}" ] && L=logs/tia-tb-audio-selfcheck-mutants.log && : > $L; rc=0
one() { f=$1; shift; iverilog -g2012 -o $M/m.vvp tb/tia/tb_audio.sv $f 2>>$L && vvp -n $M/m.vvp "$@" | grep -E '^(PASS|FAIL:)'; }
if [ -z "${MUTANTS_ONLY:-}" ]; then r=$(one $D/audio.v); echo "unmutated audio model (sections A-F): $r" | tee -a $L; [ "$r" = PASS ] || rc=1; fi
Q="'"
mut() { n=$1; sec=$2; shift 2; sed "$@" $D/audio.v > $M/audio.v; cmp -s $D/audio.v $M/audio.v && { echo "mutant $n: SED NO-OP" | tee -a $L; rc=1; return; }
  r=$(one $M/audio.v +only=$sec); echo "mutant $n (section $sec): $r" | tee -a $L; case "$r" in FAIL:*) ;; *) rc=1;; esac; }
mut "AUDC for the Q step taken at AΦ1 end, not at AΦ2 end (write in AΦ2 missed)" C -e 's/reg a1p, a2p;/reg a1p, a2p; reg [3:0] cs;/' -e 's/x1 <= (v==audf);/x1 <= (v==audf); cs <= audc;/' -e "s/if (sen) s <= {s\[2:0\], p_f};/if (sen) s <= {s[2:0], (cs==0)?1${Q}b1:pp};/"
mut "Q chain shows one CLK late" B -e 's/if (a2p & ~aphi2) begin/if (a2d) begin/' -e 's/a1p<=aphi1; a2p<=aphi2;/a1p<=aphi1; a2p<=aphi2; a2d<=(a2p \& ~aphi2);/' -e 's/reg a1p, a2p;/reg a1p, a2p, a2d;/'
mut "AUDF/AUDC sampled at the AΦ1 rise, not its end (write in AΦ1 missed)" C -e 's/if (a1p & ~aphi1) begin/if (~a1p \& aphi1) begin/'
mut "Q6 polarity inverted" B -e 's/s <= {s\[2:0\], p_f}/s <= {s[2:0], ~p_f}/'
mut "AUDV one CLK late (two flops)" D -e "s/assign aud = s9 ? audv : 4.d0;/reg [3:0] vd, ve; always @(posedge clk) begin vd<=audv; ve<=vd; end assign aud = s9 ? ve : 4${Q}d0;/"
mut "AUDV one CLK late (one flop, pre-edge hole)" D -e "s/assign aud = s9 ? audv : 4.d0;/reg [3:0] vd; always @(posedge clk) vd<=audv; assign aud = s9 ? vd : 4${Q}d0;/"
mut "s9 registered, no fall-tick bypass (pin one tick late)" A -e 's/wire s9 = .*/wire s9 = s[3];/'
mut "Q chain steps iff G2 = 1" B -e 's/if (sen) s <=/if (!sen) s <=/'
mut "divider reload instead of reset (v <- F)" B -e 's/v <= x1 ? 5.d0 : v+5.d1;/v <= x1 ? audf : v+5'"'"'d1;/'
mut "a doubled AΦ1 acts as a pair (step lost-AΦ2 pairs)" E -e 's/reg a1p, a2p;/reg a1p, a2p, pend;/' -e 's/x1 <= (v==audf);/x1 <= (v==audf); if (pend) begin x2 <= x1; if (x1) begin n <= {n[3:0], sn1}; if (sen) s <= {s[2:0], p_f}; end v <= x1 ? 5'"'"'d0 : v+5'"'"'d1; end pend <= 1;/' -e 's/x2 <= x1;$/x2 <= x1; pend <= 0;/'
[ $rc -eq 0 ] && echo "audio selfcheck: ALL AS EXPECTED" | tee -a $L || echo "audio selfcheck: PROBLEM" | tee -a $L
exit $rc
