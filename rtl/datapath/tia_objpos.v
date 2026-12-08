// TIA object position counter + object clock (spec 6.5 "Object clock", 4.3; chip-2600#126).
// One instance per object (P0, P1, M0, M1, BL).
//
// Update tick contract (spec 4.3 C5/C6): the block works on colour-clock updates. `cc` alternates every tick: in a tick with
// cc = 1 the NEXT clk edge performs the update for colour clock n from the inputs of that tick (motck, ec, res for colour clock n);
// in a tick with cc = 0 the next edge only reloads the pixel outputs of the scanners (tia_pgfx/tia_mbgfx). So the pixel
// outputs change only at even ticks (C6) and pixel x shows the state after the update of colour clock 68 + x - 1.
// So that pixel x reflects the advances of colour clock 68 + x, `motck` and `ec` are LOOKAHEAD inputs: in the cc tick of colour
// clock n the top presents them for colour clock n + 1 (HBLANK is known one clock ahead; ec = L at HPHI1 time is the same
// as one clock earlier because L only changes at HPHI2). `res` is not early: the level that opens at tick 2s is seen at update s.
// Ports:
//   clk, rst     in 1  clock (one tick); synchronous reset: counter 0, ring 0, pipeline empty
//   cc           in 1  1 in the tick whose following edge is the colour-clock update (see above)
//   motck        in 1  lookahead: 1 if colour clock n + 1 is visible (0 in HBLANK including the comb; VBLANK does not stop it)
//   ec           in 1  lookahead: HMOVE extra pulse of this object falls in colour clock n + 1 (tia_hmove ec[i], stretched)
//   res          in 1  RESxx write strobe, the spec 4.3 C3 level (3 ticks). Edge-detected here: acts once, at the update of the
//                      colour clock in which the level opens (s = 3c + 3). An advance in s or in s + 1 (the window overlap) is lost: reset wins.
//   lock_in      in 1  missile only: `lockpt` of the missile's player (tia_pgfx). Tie 0 elsewhere.
//   resmp        in 1  missile only: RESMPx D1. While 1, lock_in resets this counter like a RES. Tie 0 elsewhere.
//   nusiz        in 3  NUSIZ D2..D0 (tie 000 for the ball)
//   q            out 6 counter state, q[0]=Q1 .. q[5]=Q6 (as tia_poly6)
//   start_main   out 1 1 while the counter is in the wrap decode (101101, count 39)
//   start_copy   out 1 1 while the counter is in a copy decode enabled by nusiz
//   adv1, adv2   out 1 the object takes a first / second advance in this update (0, 1 or 2 advances; spec 6.5: HBLANK ec ? 1 : 0;
//                      visible 1, but 2 in the ec colour clock and 0 in the next). Valid in the cc tick, for the scanner.
//   stA, stB     out 1 the object's start fires at the first / second advance of this update (scanner begins bit 0 / k = 0)
//   mainA, mainB out 1 the start is the main copy (not a NUSIZ copy), same advance as stA / stB
// Parameters:
//   LAND  start-delay pipeline length in advances: counter event -> first pixel. 7 for players, 6 for missile and ball (the
//         "players start 1 clock after missiles and the ball", spec 6.5 landing rule s+5 / s+4).
//   BALL  1 for the ball: a RES also starts the ball on the same line (spec 6.5, RESBL at s + 4).
// Counting: the ÷4 twisted ring takes one advance per object-clock pulse; the counter steps once per 4 advances (period 160).
// Landing: counter and ring reset at the update of colour clock s; first pixel P s+5, M/BL s+4. A RES in HBLANK holds the reset
// until blank ends, so P lands at 3 and M/BL at 2 on a plain line (8 more with the comb: 11 and 10). A visible RES leaves in-flight start delays (the D1 pipeline) running, except the start injected at advance s when `off` is set (#214); while the counter is held they keep advancing (#195); a RES in HBLANK replaces them with the blank-arm start (#225). The hold freezes the counter and ring only in the first visible clock: HMOVE extra pulses that follow the strobe in the same HBLANK count as advances (spec 6.5, #203). [check LD s3, s5]
// Start timing (#205, #209): a start is injected on the step that LEAVES the decode state (as the reference), so a RES while the counter sits in the state draws nothing. The in-flight pipeline is handled as in the Landing note above (#195, #214, #225). Sample phase and depth follow `off` (ring one advance behind the ref's after a visible RES).
`default_nettype none
module tia_objpos #(
    parameter integer LAND = 7,
    parameter         BALL = 1'b0
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       cc,
    input  wire       motck,
    input  wire       ec,
    input  wire       res,
    input  wire       lock_in,
    input  wire       resmp,
    input  wire [2:0] nusiz,
    output wire [5:0] q,
    output wire       start_main,
    output wire       start_copy,
    output wire       adv1,
    output wire       adv2,
    output wire       stA,
    output wire       stB,
    output wire       mainA,
    output wire       mainB
);
    reg  [5:0] qr;
    reg  [1:0] ph;          // ÷4 ring phase (advances mod 4)
    reg        sk;          // previous update was the 2-advance of a merge: this visible one gets 0
    reg        rsk;         // sk as it would be with no strobe (the raw advances feeding a running scan)
    reg        lose;        // the update after a RES: its advance is lost too (window overlap)
    reg        hold;        // RES in HBLANK: reset held (ec ignored) until blank ends
    reg        res_d;
    reg        mcur;        // motck of the previous update = visibility of THIS colour clock (a RES is classified by s, not by the lookahead s + 1; #255)
    reg        frz;         // the first-visible-clock freeze (hz) has happened since the last strobe (the ring now lags the ref's by one advance)
    reg        lkd;         // the last update was a lock reset
    reg        off;         // last RES was visible: the ring runs one advance behind the ref's (ref resets at s, s+1; this at s+1, s+2)
    localparam [2:0] LC = (LAND == 7) ? 3'd4 : 3'd3;    // L = the LC-th advance after the window (4th player, 3rd missile/ball), spec 6.5 (#266)
    // Starts in flight over a real RES strobe (spec 6.5 "RES vs what is already in flight", #266): a shadow of the start pipelines that keeps shifting on the RAW
    // advances (radv, as with no strobe). sm/sc: main / copy bits not yet due; am/ac: due since the strobe (they fire together on L). eo = the ref's clock offset
    // from the strobe (this update is the ref's clock s + 1: update u takes the advances of colour clock u + 1), kk = counted advances so far.
    reg        act;
    reg [LAND-1:0] sm, sc;
    reg        am, ac;
    reg [2:0]  kk;
    reg [1:0]  eo;
      reg [LAND-1:0] dm, dc;  // start-delay pipelines (main / copy), index m = advances since the counter event, minus 1
    assign q = qr;
    // The start fires when the counter is left (ref: tia_objclk steps OUT of the decode state; spec 6.5 start D1s on the stepping phase), so a RES while
    // the counter sits in the state draws nothing (#209). The ref's ring steps its counter at its 2nd advance of 4 (ring state 11); this counter steps at the
    // 4th (ph == 3), 2 advances later, so the decode is sampled at ph == 1 (the state still held then is the one the ref leaves) and injected 2 deep (sd; 1 deep when the ring is one advance behind, see off).
    localparam [LAND-1:0] INJ = {{(LAND-1){1'b0}}, 1'b1} << 4;

    /* verilator lint_off UNUSEDSIGNAL */
    wire err;   // ERR needs no output here: nxt() sends it to 0
    /* verilator lint_on UNUSEDSIGNAL */
    wire wrap, c3, c7, c15;
    tia_objdec u_dec (.q(qr), .err(err), .wrap(wrap), .c3(c3), .c7(c7), .c15(c15));
    assign start_main = wrap;
    wire en3  = (nusiz == 3'b001) | (nusiz == 3'b011);
    wire en7  = (nusiz == 3'b010) | (nusiz == 3'b011) | (nusiz == 3'b110);
    wire en15 = (nusiz == 3'b100) | (nusiz == 3'b110);
    assign start_copy = (c3 & en3) | (c7 & en7) | (c15 & en15);

    wire real_rs = res & ~res_d;   // a real strobe (the blank arm is only for these)
    // RESMP is a level gate in each of the lock's two colour clocks n (lock_in) and n + 1 (lock_d), spec 6.5. Reset in n (+ n + 1): the lock proper.
    // Reset in n + 1 only (RESMP rose in n + 1): the same landing, taken one update later (ring phase 3 instead of 2). Reset in n only (RESMP fell
    // in n + 1): the advance of n + 1 is not lost (lose_e below), one pixel before the contract.
    reg  lock_d;                   // lock_in of the previous update
    wire lk1 = resmp & lock_in;
    wire lk2 = resmp & lock_d & ~lkd;
    wire lk  = lk1 | lk2;
    wire rs = real_rs | lk;
    // RESMP rose in n + 1 and n + 1 is the first HBLANK clock (lock at pixel 159, RESMP 0 in n): the lock's two clocks are n (visible, last) and n + 1, so the ring
    // is left where the lock at 159 leaves it (no HBLANK hold, one lost advance): taken as a lock whose reset was visible (spec 6.5 "RESMP is a level gate", #482).
    wire lkm = lk2 & ~lk1 & ~mcur;
    // A lock whose last visible clock is the line's last (pixel 159) or whose 2nd clock is HBLANK: HBLANK holds no advance, so the in-flight start is re-phased to
    // L = the 3rd advance after the lock, counted on the next line (pixel 2; spec 6.5 "A start in flight across the lock", #393, #396). Same shadow as a RES.
    reg        lkc;         // the last update was such a lock capture (take it once per lock)
    wire       lkx = (lk & ~motck) & ~lkc;
    wire       lkv = lk & motck;   // a visible lock is a strobe for the in-flight shadow too (#376, #404): the start in flight is re-phased to L = n + 4 (n + 3 on a release in n + 1)   // lock in 159 (1st clock) or its 2nd clock in HBLANK after a lock at 158

    // advance count of this update
    // Reset wins: an advance in any colour clock that overlaps the strobe window (s, and the first tick of s + 1) is lost.
    wire lose_e = lose & ~(lkd & ~resmp);   // lock's 2nd clock: the advance is lost only if RESMPx is still 1 there (level gate, spec 6.5; #369)
    wire [1:0] nadv = (rs | lose_e) ? 2'd0 :
                      ~motck ? {1'b0, ec} :
                      sk ? 2'd0 :
                      ec ? 2'd2 : 2'd1;

    // sequential advances (combinational, at most 2)
    reg [5:0] q1, q2; reg [1:0] p1, p2; reg [LAND-1:0] m1, m2, c1, c2;
    reg fm1, fc1, fm2, fc2;
    function [5:0] nxt(input [5:0] s);
        nxt = (s == 6'b101101 || s == 6'b111111) ? 6'd0 : {s[4:0], ~(s[4] ^ s[5])};
    endfunction
    // decode of the state in poly order: Q1 is q[0]; objdec reads q the same way, so compare with the reversed pattern
    function ev_main(input [5:0] s); ev_main = ({s[0],s[1],s[2],s[3],s[4],s[5]} == 6'b101101); endfunction
    // Copy decode, NOT yet gated by NUSIZ: {count 15, count 7, count 3} one-hot. The enable is applied one update later (jcA/jcB, tA/tB below), with
    // the NUSIZ of the advance's own colour clock (spec 6.5 Start, #342, #358): update u computes the advances of colour clock u + 1, and a write whose
    // window opens in u + 1 changes `nusiz` only in the tick of update u + 1.
    function [2:0] ev_copy(input [5:0] s);
        reg [5:0] r;
        begin
            r = {s[0],s[1],s[2],s[3],s[4],s[5]};
            ev_copy = {r == 6'b111001, r == 6'b101111, r == 6'b111000};
        end
    endfunction
    function en_t(input [2:0] t, input [2:0] n);   // is the copy type t enabled by NUSIZ n
        en_t = (t[0] & (n == 3'b001 || n == 3'b011)) | (t[1] & (n == 3'b010 || n == 3'b011 || n == 3'b110)) | (t[2] & (n == 3'b100 || n == 3'b110));
    endfunction
    // Only for an object whose strobe was visible (`off`): its injection is one advance ahead of the ref's decision (smp 0), so the enable is read one update
    // later. After an HBLANK strobe (smp 1) the injection update is the decision clock itself and the enable is read at once (HMOVE-line regression, #367 review).
    // copy start bits injected by the last update, per advance (positions in dc after it) and their types; resolved against this update's nusiz
    reg [LAND-1:0] jcA, jcB;
    reg [2:0]      tA, tB;
    wire [LAND-1:0] dc_e = dc & ~(en_t(tA, nusiz) ? {LAND{1'b0}} : jcA) & ~(en_t(tB, nusiz) ? {LAND{1'b0}} : jcB);
    reg stp;
    // NUSIZ as the last advancing update saw it, and whether the update before this one took no advance: after an HBLANK strobe the ring is one advance behind the
    // ref's, so the sample falls on the advance AFTER the ref's step-out; across a gap (HMOVE pulses in HBLANK) the step-out clock is the last advancing update's (#371).
    reg [2:0] nza; reg gap;
    wire [2:0] nz_s = gap ? nza : nusiz;
    wire [LAND-1:0] dm_k = dm & ~((motck & off) ? lm : {LAND{1'b0}});   // pipelines minus the starts the late-seen RES's own update injected
    wire [LAND-1:0] dc_k = dc_e & ~((motck & off) ? lc : {LAND{1'b0}});
    reg [LAND-1:0] jm, jc, lm, lc, jA, jB; reg [2:0] kA, kB;   // start bits injected by the last update only (positions in dm/dc after it); a visible RES drops them (below)
    wire [1:0] smp = off ? 2'd0 : 2'd1;
    // injection depth: same landing either way. The ring is one advance behind the ref's after an HBLANK strobe only once the first-visible-clock freeze
    // (hz) has taken place (`frz`); a start sampled before it (HMOVE pulses carry the decode to the comb's end, HM $60/$70, #391) has no lag: inject 1 deep.
    wire [2:0] sd  = (off | ~frz) ? 3'd1 : 3'd2;
    // The step-out after a gap of HBLANK updates (a lone extra pulse) is a single advance: NUSIZ of its own colour clock is the next update's, so the enable is
    // deferred like the visible-strobe one (jA/tA), not taken from the stale value kept across the gap (#470, #447).
    // With the ring lagging (~off & frz) the sample is the advance AFTER the ref's step-out, 4 cc later across HBLANK pulses: its enable is NUSIZ of the
    // step-out's own clock (nz_s = nza across the gap), read at once; a write in between must not enable it (whole-TIA seed 17, #491).
    wire dfr = off | (gap & ~motck & (off | ~frz));
    wire hz = hold & motck;   // the held reset freezes the counter and ring only in the first visible clock; HMOVE pulses in HBLANK count (spec 6.5, #203)
    always @* begin
        stp = 1'b0; jm = {LAND{1'b0}}; jc = {LAND{1'b0}}; jA = {LAND{1'b0}}; jB = {LAND{1'b0}}; kA = 3'd0; kB = 3'd0;
        // advance 1
        q1 = qr; p1 = ph; m1 = dm; c1 = dc_e; fm1 = 0; fc1 = 0;
        if (nadv >= 1) begin
            fm1 = dm[LAND-1]; fc1 = dc_e[LAND-1];
            m1 = {dm[LAND-2:0], 1'b0}; c1 = {dc_e[LAND-2:0], 1'b0};
            stp = (ph == 2'd3) & ~hz; p1 = hz ? ph : ph + 2'd1;
            if (stp) q1 = nxt(qr);
            if ((ph == smp) & ~hz) begin
                if (ev_main(qr)) m1[sd] = 1'b1;
                if (dfr ? |ev_copy(qr) : en_t(ev_copy(qr), nz_s)) c1[sd] = 1'b1;
                jm[sd] = ev_main(qr); jc[sd] = dfr ? |ev_copy(qr) : en_t(ev_copy(qr), nz_s); jA[sd] = dfr & |ev_copy(qr); kA = dfr ? ev_copy(qr) : 3'd0;
            end
        end
        // advance 2
        q2 = q1; p2 = p1; m2 = m1; c2 = c1; fm2 = 0; fc2 = 0;
        if (nadv == 2) begin
            fm2 = m1[LAND-1]; fc2 = c1[LAND-1];
            m2 = {m1[LAND-2:0], 1'b0}; c2 = {c1[LAND-2:0], 1'b0};
            jm = {jm[LAND-2:0], 1'b0}; jc = {jc[LAND-2:0], 1'b0}; jA = {jA[LAND-2:0], 1'b0};
            if (p1 == 2'd3 && !hz) q2 = nxt(q1);
            if (p1 == smp && !hz) begin
                if (ev_main(q1)) m2[sd] = 1'b1;
                // The enable is always read one update later (jcB/tB), also with no visible strobe: the step-out in advance 1 of this update (the ring lags by
                // one) and this sample belong to the same colour clock, whose NUSIZ is the next update's (#447, spec 6.5 Start, #342).
                if (|ev_copy(q1)) c2[sd] = 1'b1;
                jm[sd] = ev_main(q1); jc[sd] = |ev_copy(q1); jB[sd] = |ev_copy(q1); kB = ev_copy(q1);
            end
            p2 = hz ? p1 : p1 + 2'd1;
        end
    end
    // The scanners step a lit run on the raw advances, as with no strobe (spec 6.5 no-hold reading, #252); starts (stA/stB) come only from the
    // updates that take advances (nadv), so a RES update and the one after it start nothing.
    wire [1:0] radv = ~motck ? {1'b0, ec} : rsk ? 2'd0 : ec ? 2'd2 : 2'd1;
    assign adv1  = (radv >= 1);
    assign adv2  = (radv == 2);
    // The shadow of the starts in flight (see `act`): per raw advance k of this update, out-bit -> unchanged fire (players, ref offset 1) / due flag; the LC-th
    // counted advance (ref offset + k >= 2) fires everything due. One step per update, combinational, from the registers or (real strobe) the fresh records.
    wire [2:0] rem = LC - kk;                                  // counted advances left for an active shadow
    wire [LAND-1:0] rmask = {LAND{1'b1}} << (LAND - {29'd0, rem});
    wire old_m = act & (am | (|(sm & rmask)));                 // an earlier strobe's due-by-its-L starts: due at its L, i.e. rem advances from now (RMW double strobe, #258)
    wire old_c = act & (ac | (|(sc & rmask)));
    wire [LAND-1:0] bit_old = {{(LAND-1){1'b0}}, 1'b1} << (LAND - {29'd0, rem});
    wire [LAND-1:0] nr_m = dm_k | (old_m ? bit_old : {LAND{1'b0}});
    wire [LAND-1:0] nr_c = dc_k | (old_c ? bit_old : {LAND{1'b0}});
    wire sh_new = real_rs | lkx | lkv;
    wire [LAND-1:0] s0m = sh_new ? nr_m : sm;
    wire [LAND-1:0] s0c = sh_new ? nr_c : sc;
    wire            a0m = sh_new ? 1'b0 : am;
    wire            a0c = sh_new ? 1'b0 : ac;
    wire [2:0]      k0  = sh_new ? 3'd0 : kk;
    wire [1:0]      e0  = sh_new ? 2'd1 : eo;
    wire            act0 = sh_new | act;
    reg [LAND-1:0] sm1, sc1, sm2, sc2;
    reg am1, ac1, am2, ac2, act1, act2;
    reg [2:0] kk1, kk2;
    reg shA_m, shA_c, shB_m, shB_c;
    wire om = s0m[LAND-1], oc = s0c[LAND-1];            // out bits of advance A / B
    reg omb, ocb;
    // A release in the lock's 2nd clock (reset in n only, spec 6.5 "RESMP is a level gate"): the advance of n + 1 is kept and counts, L = n + 3 (#376, #404).
    wire relk = lkd & lose & ~resmp & ~real_rs & mcur;   // n + 1 visible; in the first HBLANK clock there is no advance to keep (part I)
    wire [2:0] pos = {1'b0, e0} + 3'd1;                 // ref offset + k of advance B
    always @* begin
        sm1 = s0m; sc1 = s0c; am1 = a0m; ac1 = a0c; kk1 = k0; act1 = act0;
        shA_m = 1'b0; shA_c = 1'b0; shB_m = 1'b0; shB_c = 1'b0;
        if (act0 && radv >= 2'd1) begin
            sm1 = {s0m[LAND-2:0], 1'b0}; sc1 = {s0c[LAND-2:0], 1'b0};
            if ({1'b0, e0} == 3'd1 && LAND == 7) begin   // players: the unchanged advance (ref clock s + 1's first)
                shA_m = om; shA_c = oc;
            end else begin
                am1 = a0m | om; ac1 = a0c | oc;
                if ({1'b0, e0} >= 3'd2) begin
                    kk1 = k0 + 3'd1 + {2'd0, relk};
                    if (k0 + 3'd1 + {2'd0, relk} == LC) begin shA_m = am1; shA_c = ac1; act1 = 1'b0; end
                end
            end
        end
        omb = sm1[LAND-1]; ocb = sc1[LAND-1];
        sm2 = sm1; sc2 = sc1; am2 = am1; ac2 = ac1; kk2 = kk1; act2 = act1;
        if (act1 && radv == 2'd2) begin
            sm2 = {sm1[LAND-2:0], 1'b0}; sc2 = {sc1[LAND-2:0], 1'b0};
            if (pos == 3'd1 && LAND == 7) begin
                shB_m = omb; shB_c = ocb;
            end else begin
                am2 = am1 | omb; ac2 = ac1 | ocb;
                if (pos >= 3'd2) begin
                    kk2 = kk1 + 3'd1;
                    if (kk1 + 3'd1 == LC) begin shB_m = am2; shB_c = ac2; act2 = 1'b0; end
                end
            end
        end
    end
    assign stA   = fm1 | fc1 | shA_m | shA_c;
    assign stB   = fm2 | fc2 | shB_m | shB_c;
    assign mainA = fm1 | shA_m;
    assign mainB = fm2 | shB_m;

    always @(posedge clk) begin
        if (rst) begin lock_d <= 1'b0; res_d <= 1'b0; mcur <= 1'b0; nza <= 3'd0; gap <= 1'b0; end
        else if (cc) begin lock_d <= lock_in; res_d <= res; mcur <= motck; gap <= ~|nadv; if (!gap) nza <= nusiz; end   // edge seen at cc ticks only: the level rises on a non-cc tick
        if (rst) begin
            frz <= 1'b0;
            qr <= 6'd0; ph <= 2'd0; sk <= 1'b0; rsk <= 1'b0; hold <= 1'b1; lose <= 1'b0; off <= 1'b0; lkd <= 1'b0; lkc <= 1'b0;   // rst leaves the object as a RES in HBLANK (spec 5)
            act <= 1'b0; sm <= {LAND{1'b0}}; sc <= {LAND{1'b0}}; am <= 1'b0; ac <= 1'b0; kk <= 3'd0; eo <= 2'd1; dm <= {LAND{1'b0}}; dc <= {LAND{1'b0}}; lm <= {LAND{1'b0}}; lc <= {LAND{1'b0}};
            jcA <= {LAND{1'b0}}; jcB <= {LAND{1'b0}}; tA <= 3'd0; tB <= 3'd0;
        end else if (cc) begin
            rsk <= motck & (radv == 2'd2) & ~hold;
            lkc <= lkx;
            act <= act2; sm <= sm2; sc <= sc2; am <= am2; ac <= ac2; kk <= kk2; eo <= (e0 == 2'd3) ? 2'd3 : e0 + 2'd1;
            if (rs) begin
                qr <= 6'd0; ph <= real_rs ? 2'd0 : lk2 ? 2'd3 : 2'd2; sk <= 1'b0;
                hold <= ~mcur & ~lkm; lose <= mcur | lkm; off <= mcur | lkm; lkd <= ~real_rs; frz <= 1'b0;
                // A visible RES: the ref loses the advance of colour clock s, this block still takes it (it sees the RES one update late), so a start that advance
                // injected is dropped; in HBLANK the ref's advance (an HMOVE pulse) really happened before the strobe and the start stays (#214 review).
                lm <= {LAND{1'b0}}; lc <= {LAND{1'b0}}; jcA <= {LAND{1'b0}}; jcB <= {LAND{1'b0}}; tA <= 3'd0; tB <= 3'd0;
                // A real strobe issues no start of its own for players and missiles, in HBLANK too (spec 6.5, #266): the pipelines are emptied. What was in flight
                // (dm_k / dc_k) is carried by the shadow above (act, sm, sc), which re-phases it to L or drops it. A visible lock reset is a strobe for the shadow too (lkv: spec 6.5 "A start in flight across the lock", #376, #404).
                dm <= (real_rs | lkx | lkv) ? {LAND{1'b0}} : dm_k;
                dc <= (real_rs | lkx | lkv) ? {LAND{1'b0}} : dc_k;
                // RESBL's own start stays: first pixel at s + 4; in HBLANK the first visible advance now reaches dm, so start one deeper (blank arm, pixel 2).
                if (BALL & real_rs) dm <= mcur ? INJ : (INJ >> 1);
            end else begin
                qr <= q2; ph <= p2; dm <= m2; dc <= c2; lm <= jm; lc <= jc; jcA <= jA; jcB <= jB; tA <= kA; tB <= kB;
                if (hold & motck) begin hold <= 1'b0; frz <= 1'b1; end
                lose <= 1'b0; lkd <= 1'b0;
                // A lock whose first update was the last visible clock but one: the lost advance of its 2nd clock (the ref's s+1 reset) falls in HBLANK, where the
                // ref has no advance to lose, so the ring is one advance further behind than the ph = 2 it was reset to (#233 review, lock at pixel 158).
                // The same when RESMPx fell in that 2nd clock but it is the first HBLANK clock (lock at pixel 159, mcur = 0): there is no advance to keep either, so the
                // release leaves the ring exactly where the unreleased lock does (spec 6.5 "RESMP is a level gate"; #476, #475 parts I/J).
                if ((lose_e | (lose & ~mcur)) & lkd & ~motck) ph <= 2'd1;
                if (motck) sk <= (nadv == 2'd2) & ~hold;
                else sk <= 1'b0;
            end
        end
    end
endmodule
`default_nettype wire
