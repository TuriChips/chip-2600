// Testbench T1-T3 (horizontal timing): tia_htime. Spec: docs/spec.md 4.1 (line, decode table, box table), 4.2 (Phi0, Phi2 edge, RSYNC origin),
// 4.3 C1/C3/C5 (tick contract), 5 (reset), 6.2 (syn/blk), 6.3 (WSYNC/RDY), 6.6 (HMOVE comb, the c table).
// Ports (Zura's header, rtl/control/tia_htime.v): clk rst rsyn wsync_s hmove_s vsync vblank -> hphi1 hphi2 ccstep clkhi q shb hblank hsync cburst syn blk rdy
//   aphi1 aphi2 cntd phi0 ce hmove_lat.  `clk` is one tick per HALF colour clock (D2): colour clock n = ticks 2n, 2n+1; 456 ticks per line.
// Time: tick numbers are relative to a line origin O ("CLK 0", the tick in which SHB rises; the counter enters 000000). An output "high in CLK a..b" is
//   high in ticks 2a .. 2b-1.  Inputs for tick t are applied just before the posedge that starts it; outputs are sampled 1 ns after that posedge (value
//   in tick t, spec 4.3 contract).  A write strobe for CPU cycle c is a level high in ticks 6c+6, 6c+7, 6c+8 of its line (4.3 C3).
// Expected values come from the spec only: the 4.1 table, the counter rule new Q1 = XNOR(Q5,Q6), 4.2 (Phi2 = Phi0 falls at tick 6k), 4.3, 6.3, 6.6.  No RTL
//   and no ref/tia_htime.py is read for them.
// Asserted: T1 every tick of every line (shb hblank hsync cburst aphi1 aphi2 q hphi1 hphi2 clkhi ccstep phi0 syn blk), with and without the HMOVE comb
//   (c = 0..75, 6.6 table), VSYNC/VBLANK in 4 modes; T2 Phi0 = OSC/3 and Phi2 falls at tick 6k, from 3 counter x 2 CLK x 4 ring x 16 divider start
//   states (forced by hierarchical writes: dut.p, dut.clk_r, dut.u_cnt.q, dut.l1t/q1b/m2/q2); one ce per Phi2 cycle; T3 WSYNC for every c = 0..75
//   (6.3: c = 75 ignored, c = 0 a full line) and RSYNC for c = 0..74 (origin at tick 6c+12, Phi0 clean); 5 reset state, also mid-line.
// REPORT only (spec [check]): CNTD phase (4.1), RDY lead time before SHB (6.3), first-line length after rst (5), RSYNC c = 75 (4.2: SHB at 228 or 231),
//   syn polarity/gate (6.2: OR is assumed, asserted here as the spec's only reading), ce phase.
`timescale 1ns/1ps
module tb_htime;
  localparam int LINE = 456;
  localparam int NMAX = 8192;
  logic clk = 0, rst = 0, rsyn = 0, wsync_s = 0, hmove_s = 0, vsync = 0, vblank = 0;
  wire hphi1, hphi2, ccstep, clkhi, shb, hblank, hsync, cburst, syn, blk, rdy, aphi1, aphi2, cntd, phi0, ce, hmove_lat, hp2_pre, cntd_pre;
  wire [5:0] q;
  tia_htime dut (.clk(clk), .rst(rst), .rsyn(rsyn), .wsync_s(wsync_s), .hmove_s(hmove_s), .vsync(vsync), .vblank(vblank),
                 .hphi1(hphi1), .hphi2(hphi2), .ccstep(ccstep), .clkhi(clkhi), .q(q), .shb(shb), .hblank(hblank), .hsync(hsync),
                 .cburst(cburst), .syn(syn), .blk(blk), .rdy(rdy), .aphi1(aphi1), .aphi2(aphi2), .cntd(cntd), .phi0(phi0), .ce(ce),
                 .hmove_lat(hmove_lat), .hp2_pre(hp2_pre), .cntd_pre(cntd_pre));
  always #5 clk = ~clk;

  int errs = 0, nchk = 0, nprint = 0;
  task automatic fail(input string m); errs++; if (nprint < 40 || $test$plusargs("all")) begin nprint++; $display("FAIL %s", m); end endtask
  task automatic chk(input string m, input int got, input int exp);
    nchk++; if (got !== exp) fail($sformatf("%s: got %0d expected %0d", m, got, exp));
  endtask

  // ---- spec counter table (4.1: new Q1 = XNOR(Q5, Q6), Q1..Q6 = bit 0..5, from 000000) ----
  logic [5:0] st [0:63];
  initial begin
    st[0] = 6'b000000;
    for (int i = 1; i < 64; i++) st[i] = {st[i-1][4:0], ~(st[i-1][4] ^ st[i-1][5])};
  end

  // ---- per-tick record: outputs sampled in tick T, and the vsync/vblank applied ----
  logic [5:0] r_q [0:NMAX-1];
  logic [15:0] r_o [0:NMAX-1];
  logic r_hl [0:NMAX-1];
  logic r_vs [0:NMAX-1], r_vb [0:NMAX-1];
  // r_o bits
  localparam int B_SHB = 0, B_HB = 1, B_HS = 2, B_CB = 3, B_SYN = 4, B_BLK = 5, B_RDY = 6, B_A1 = 7, B_A2 = 8, B_CD = 9, B_P0 = 10,
                 B_H1 = 11, B_H2 = 12, B_CC = 13, B_CK = 14, B_CE = 15;
  int skA = 0, skH = 0;    // check_line: skip aphi1/aphi2 for rel < skA, hsync/cburst/syn for rel < skH (RSYNC new line: old-line DL state and late pulses, 4.1 table, 4.2 "after an RSYNC")
  int T = 0;               // absolute tick = index of the next sample
  int O1 = -1;             // tick of the first SHB rise after reset (the first line origin)
  int vmode = 0;           // 0 patterned, 1 vsync=1, 2 vblank=1, 3 both, 4 none
  // strobe schedule: offsets from O1 of the first tick of each 3-tick window; -1 = none. rstoff: 2-tick reset at that offset.
  int ws_off = -1, rs_off = -1, hm_off = -1, rst_off = -1;
  int fp = -1, fclk = 0, fq = 0, fdiv = 0;     // forced start state (fp < 0: none)

  function automatic logic in_win(input int off);
    return (O1 >= 0 && off >= 0 && (T - O1) >= off && (T - O1) <= off + 2);
  endfunction

  task automatic step(input logic r);
    logic vs_n, vb_n;
    case (vmode)
      0: begin vs_n = ((T / 29) % 3) == 0; vb_n = ((T / 41) % 4) == 1; end
      1: begin vs_n = 1; vb_n = 0; end
      2: begin vs_n = 0; vb_n = 1; end
      3: begin vs_n = 1; vb_n = 1; end
      default: begin vs_n = 0; vb_n = 0; end
    endcase
    @(negedge clk);
    rst = r; vsync = vs_n; vblank = vb_n;
    wsync_s = in_win(ws_off); rsyn = in_win(rs_off); hmove_s = in_win(hm_off);
    @(posedge clk); #1;
    if (fp >= 0 && T == 1) begin   // forced start state, one tick after rst falls (T = 0 is the reset tick)
      dut.p = fp[1:0]; dut.clk_r = fclk[0]; dut.u_cnt.q = fq[5:0];
      dut.l1t = fdiv[0]; dut.q1b = fdiv[1]; dut.m2 = fdiv[2]; dut.q2 = fdiv[3]; #1;
    end
    r_o[T] = {ce, clkhi, ccstep, hphi2, hphi1, phi0, cntd, aphi2, aphi1, rdy, blk, syn, cburst, hsync, hblank, shb};
    r_q[T] = q; r_hl[T] = hmove_lat; r_vs[T] = vs_n; r_vb[T] = vb_n;
    if (T > 0 && O1 < 0 && shb && !r_o[T-1][B_SHB]) O1 = T;
    T++;
  endtask

  // reset for 2 ticks (T = 0, 1 are reset ticks), then run until T == n
  task automatic run_reset();
    T = 0; O1 = -1;
    step(1); step(1);
  endtask
  task automatic run_to(input int n);
    while (T < n) step(0);
  endtask

  // ---- spec expectations for one line, tick rel from the origin ----
  function automatic logic in_rng(input int rel, input int a, input int b);   // CLK a..b-1  -> ticks 2a .. 2b-1
    return (rel >= 2*a && rel < 2*b);
  endfunction

  // Check outputs of ticks [O+lo, O+hi) against the spec line for origin O. comb: HBLANK ends at CLK 76 instead of 68.
  task automatic check_line(input string tag, input int O, input int lo, input int hi, input logic comb);
    int rel, t; logic e_shb, e_hb, e_hs, e_cb, e_a1, e_a2;
    for (rel = lo; rel < hi; rel++) begin
      t = O + rel;
      e_shb = in_rng(rel, 0, 4);
      e_hb  = (rel < 2 * (comb ? 76 : 68));
      e_hs  = in_rng(rel, 20, 36);
      e_cb  = in_rng(rel, 36, 52);
      e_a1  = in_rng(rel, 4, 8) | in_rng(rel, 76, 80);
      e_a2  = in_rng(rel, 36, 40) | in_rng(rel, 148, 152);
      chk($sformatf("%s rel %0d shb", tag, rel),    r_o[t][B_SHB], e_shb);
      chk($sformatf("%s rel %0d hblank", tag, rel), r_o[t][B_HB],  e_hb);
      if (rel >= skH) begin
        chk($sformatf("%s rel %0d hsync", tag, rel),  r_o[t][B_HS],  e_hs);
        chk($sformatf("%s rel %0d cburst", tag, rel), r_o[t][B_CB],  e_cb);
      end
      if (rel >= skA) begin
        chk($sformatf("%s rel %0d aphi1", tag, rel),  r_o[t][B_A1],  e_a1);
        chk($sformatf("%s rel %0d aphi2", tag, rel),  r_o[t][B_A2],  e_a2);
      end
      chk($sformatf("%s rel %0d q", tag, rel),      r_q[t],        st[rel / 8]);
      chk($sformatf("%s rel %0d hphi2", tag, rel),  r_o[t][B_H2],  (rel % 8) < 2);
      chk($sformatf("%s rel %0d hphi1", tag, rel),  r_o[t][B_H1],  (rel % 8) == 4 || (rel % 8) == 5);
      chk($sformatf("%s rel %0d clkhi", tag, rel),  r_o[t][B_CK],  (rel % 2) == 0);
      chk($sformatf("%s rel %0d ccstep", tag, rel), r_o[t][B_CC],  (rel % 2) == 0);
      chk($sformatf("%s rel %0d phi0", tag, rel),   r_o[t][B_P0],  (rel % 6) >= 3);
      if (rel >= skH) chk($sformatf("%s rel %0d syn", tag, rel),    r_o[t][B_SYN], e_hs | r_vs[t]);
      else chk($sformatf("%s rel %0d syn = hsync | vsync", tag, rel), r_o[t][B_SYN], r_o[t][B_HS] | r_vs[t]);
      // spec 6.2 (#183): VBLANK D1 reaches blk 2 ticks (1 colour clock) after the register changes. r_vb[T] is the input in force at edge T (the register changed after edge T-1), blk is sampled after edge T, so 2 ticks of delay show as r_vb[t-1] (0 delay would be r_vb[t]).
      chk($sformatf("%s rel %0d blk", tag, rel),    r_o[t][B_BLK], e_hb | ((t >= 1) && r_vb[t-1]));
    end
  endtask

  // Phi0 / Phi2 only: falls at tick 6k from O, 50 % duty; one ce per 6 ticks. Absolute ticks [a, b).
  task automatic check_phi(input string tag, input int O, input int a, input int b);
    for (int t = a; t < b; t++) begin
      int rel; rel = ((t - O) % 6 + 6) % 6;
      chk($sformatf("%s T %0d phi0", tag, t - O), r_o[t][B_P0], rel >= 3);
    end
  endtask
  task automatic check_ce(input string tag, input int O, input int a, input int b);
    int n;
    for (int t = a; t + 6 <= b; t += 6) begin   // sliding window of 6 ticks aligned to the origin phase
      n = 0; for (int u = t; u < t + 6; u++) n += r_o[u][B_CE];
      chk($sformatf("%s T %0d ce per 6 ticks", tag, t - O), n, 1);
    end
  endtask

  // ================= scenarios =================
  int c, k, m;
  int lag_cases = 0, qk = 1;
  int t_set, t_rel, nf;

  // T1 free lines, all vsync/vblank modes. Origin from the first SHB rise; 5 lines checked.
  task automatic t1_free(input int vm);
    vmode = vm; fp = -1; ws_off = -1; rs_off = -1; hm_off = -1; rst_off = -1;
    run_reset(); run_to(5000);
    chk($sformatf("T1 vm%0d an origin was found (first SHB rise)", vm), (O1 >= 0), 1);
    if (O1 >= 0) begin
      for (k = 0; k < 4; k++) check_line($sformatf("T1 vm%0d line %0d", vm, k), O1 + k*LINE, 0, LINE, 0);
      check_ce($sformatf("T1 vm%0d", vm), O1, O1, O1 + 4*LINE);
    end
    if (vm == 0 && O1 >= 0) begin
      // report: first-line length after rst, CNTD phase
      $display("REPORT [check 5] first SHB rise %0d ticks (= CLK %0d) after the first reset tick (reset held 2 ticks)", O1, O1/2);
      begin : cntd_rep
        int f, l; f = -1; l = -1;
        for (int rel = 0; rel < LINE; rel++) if (r_o[O1 + LINE + rel][B_CD]) begin if (f < 0) f = rel; l = rel; end
        $display("REPORT [check 4.1] CNTD high in ticks %0d..%0d of a line = CLK %0d..%0d (spec table says 148-152; an HPHI2-in/HPHI1-out box would give 146-150)", f, l, f/2, (l+1)/2);
      end
      begin : ce_rep
        int ph; ph = -1;
        for (int rel = 0; rel < 6; rel++) if (r_o[O1 + LINE + rel][B_CE]) ph = rel;
        $display("REPORT ce is high in tick 6k + %0d (Phi0 falls in tick 6k, D3: one ce per Phi2 cycle)", ph);
      end
    end
  endtask

  // T1 comb: HMOVE strobe at c in a line. Expect comb in that line for c <= 19 (6.6), in the next line for c = 74, 75, never otherwise.
  task automatic t1_comb(input int cc);
    logic cb [0:6]; int L;
    vmode = 0; fp = -1; ws_off = -1; rs_off = -1; rst_off = -1;
    hm_off = 2*LINE + 6*cc + 6;       // line 2 (or its end)
    run_reset(); run_to(5500);
    for (int i = 0; i < 7; i++) cb[i] = 0;
    if (cc <= 19) cb[2] = 1;
    if (cc >= 74) cb[3] = 1;
    if (O1 >= 0) begin
      for (L = 0; L < 6; L++) check_line($sformatf("T1 comb c=%0d line %0d", cc, L), O1 + L*LINE, 0, LINE, cb[L]);
    end else fail($sformatf("T1 comb c=%0d no origin", cc));
    hm_off = -1;
  endtask

  // T3 WSYNC at c: strobe in line 2. 6.3: c = 75 ignored, c = 0 sets in its last half (full line), 1..74 sets. Released at the next SHB.
  int ws_first_low, ws_release;
  task automatic t3_wsync(input int cc);
    int base, wnd, tt;
    vmode = 4; fp = -1; rs_off = -1; hm_off = -1; rst_off = -1;
    ws_off = 2*LINE + 6*cc + 6;
    run_reset(); run_to(5000);
    if (O1 < 0) begin fail($sformatf("T3 wsync c=%0d no origin", cc)); ws_off = -1; O1 = 0; end
    base = O1;
    for (int L = 0; L < 5; L++) check_line($sformatf("T3 wsync c=%0d line %0d", cc, L), base + L*LINE, 0, LINE, 0);
    wnd = base + ws_off - O1 + O1;      // absolute tick of the window start
    wnd = O1 + ws_off;
    // before the window RDY is high from the start of line 0 to the window
    for (tt = base; tt < wnd; tt++) chk($sformatf("T3 wsync c=%0d rdy high before the write, T %0d", cc, tt - base), r_o[tt][B_RDY], 1);
    if (cc == 75) begin
      // ignored: RDY stays high for the next two lines
      for (tt = wnd; tt < base + 5*LINE; tt++) chk($sformatf("T3 wsync c=75 ignored, T %0d rdy", tt - base), r_o[tt][B_RDY], 1);
    end else begin
      // low by the end of the window, held until at least 12 ticks before the next SHB (release lead time is [check]), high by the end of that SHB
      int nxt; nxt = base + 3*LINE;      // next SHB after the line-2 write
      chk($sformatf("T3 wsync c=%0d rdy low at the end of the window", cc), r_o[wnd+2][B_RDY], 0);
      for (tt = wnd + 2; tt < nxt - 12; tt++) chk($sformatf("T3 wsync c=%0d rdy low until near SHB, T %0d", cc, tt - base), r_o[tt][B_RDY], 0);
      chk($sformatf("T3 wsync c=%0d rdy released by the end of SHB", cc), r_o[nxt+7][B_RDY], 1);
      for (tt = nxt + 8; tt < base + 5*LINE; tt++) chk($sformatf("T3 wsync c=%0d rdy high after release, T %0d", cc, tt - base), r_o[tt][B_RDY], 1);
      ws_first_low = -1; ws_release = -1;
      for (tt = wnd; tt < nxt + LINE; tt++) begin
        if (ws_first_low < 0 && !r_o[tt][B_RDY]) ws_first_low = tt - wnd;
        if (ws_first_low >= 0 && ws_release < 0 && r_o[tt][B_RDY]) ws_release = tt - nxt;
      end
      if (cc == 0 || cc == 1 || cc == 40 || cc == 74)
        $display("REPORT [check 6.3] WSYNC c=%0d: rdy first low %0d tick(s) after the window opens; released %0d tick(s) relative to SHB start (negative = before SHB; SPG p.51 note: 5 OSC prior)", cc, ws_first_low, ws_release);
    end
    ws_off = -1;
  endtask

  // T3 RSYNC at c = 0..74: origin moves to O + 6c + 12; Phi0 clean throughout.
  task automatic t3_rsync(input int cc);
    int O, Ob, wnd;
    vmode = 0; fp = -1; ws_off = -1; hm_off = -1; rst_off = -1;
    rs_off = 2*LINE + 6*cc + 6;
    run_reset(); run_to(2*LINE + 1100 + 1500);
    if (O1 < 0) begin fail($sformatf("T3 rsync c=%0d no origin", cc)); rs_off = -1; O1 = 0; end
    O = O1 + 2*LINE;                    // origin of the line the write lands in
    wnd = O + 6*cc + 6;
    Ob = O + 6*cc + 12;                 // expected new origin (4.2: CLK 3c + 6)
    check_line($sformatf("T3 rsync c=%0d old line before the write", cc), O, 0, 6*cc + 6, 0);
    check_phi($sformatf("T3 rsync c=%0d Phi2 clean", cc), O, O1, Ob + 2*LINE);
    check_ce($sformatf("T3 rsync c=%0d", cc), O, O1, Ob + 2*LINE);
    // the new line: SHB rises at Ob (and not in the ticks before, back to the window)
    // SHB changes only on HPHI2 edges and the ring is held at 00, so for c = 0 (old SHB still high at the window) it stays high into the new SHB (4.2)
    for (int tt = wnd; tt < Ob; tt++) chk($sformatf("T3 rsync c=%0d shb at tick +%0d from the window (no HPHI2 while RSYN holds the ring)", cc, tt - wnd), r_o[tt][B_SHB], (cc == 0));
    skA = 16; skH = (cc >= 18) ? 0 : 104;
    check_line($sformatf("T3 rsync c=%0d new line", cc), Ob, 0, LINE, 0);
    skA = 0; skH = 0;
    check_line($sformatf("T3 rsync c=%0d line after", cc), Ob + LINE, 0, LINE, 0);
    rs_off = -1;
  endtask

  // T3 RSYNC c = 75: REPORT only (spec 4.2 [check]: SHB at 228 or 231).
  task automatic t3_rsync75();
    int O, nsh, tt, runs, last;
    vmode = 4; fp = -1; ws_off = -1; hm_off = -1; rst_off = -1;
    rs_off = 2*LINE + 6*75 + 6;
    run_reset(); run_to(2*LINE + 1100 + 1500);
    if (O1 < 0) begin fail("T3 rsync c=75 no origin"); rs_off = -1; O1 = 0; end
    O = O1 + 2*LINE;
    $write("REPORT [check 4.2] RSYNC c=75: SHB rises (ticks from the old origin, expect 456 + 0 or 456 + 6 after it if the model's 231-only holds):");
    for (tt = O + 2; tt < O + 1100; tt++) if (r_o[tt][B_SHB] && !r_o[tt-1][B_SHB]) $write(" %0d", tt - O);
    $write("\n");
    // Phi0 half-period lengths across the write
    runs = 1; last = 3; nf = 0;
    for (tt = O + 380; tt < O + 1000; tt++) begin
      if (r_o[tt][B_P0] == r_o[tt-1][B_P0]) runs++;
      else begin if (runs != 3) nf++; runs = 1; end
    end
    $display("REPORT [check 4.2] RSYNC c=75: Phi0 half-periods not of 3 ticks in ticks 380..1000 from the old origin: %0d", nf);
    rs_off = -1;
  endtask

  // T2: Phi0 = OSC/3 from forced start states. After the first SHB rise every output is on the spec line and Phi2 falls at 6k.
  task automatic t2_start(input int pp, input int ck, input int qq, input int dv);
    string tg;
    tg = $sformatf("T2 start p%0d clk%0d q%0d div%0h", pp, ck, qq, dv);
    vmode = 4; ws_off = -1; rs_off = -1; hm_off = -1; rst_off = -1;
    fp = pp; fclk = ck; fq = qq; fdiv = dv;
    run_reset(); run_to(1600);
    fp = -1;
    if (O1 < 0 || O1 + 2*LINE > T) begin fail({tg, ": no SHB rise in time"}); O1 = 0; end
    chk({tg, " shb high exactly 8 ticks at the first origin"}, r_o[O1+7][B_SHB] & ~r_o[O1+8][B_SHB], 1);
    // the Phi2 claim of 4.2 (div3_sim.py phi2_table) is for the line after the first END, which erases the start phase: from the second origin
    if (r_o[O1][B_P0]) lag_cases++;
    check_phi({tg, " Phi2 (from the second origin)"}, O1, O1 + LINE, O1 + 2*LINE);
    check_ce(tg, O1, O1 + LINE, O1 + 2*LINE);
    check_line({tg, " line"}, O1 + LINE, 0, LINE, 0);
  endtask

  // §5 reset state at the tick after rst, then mid-line reset with latches set.
  task automatic reset_state(input string tg, input int t0);
    chk({tg, " q = 0"}, r_q[t0], 0);
    chk({tg, " shb = 0"}, r_o[t0][B_SHB], 0);
    chk({tg, " hblank = 1"}, r_o[t0][B_HB], 1);
    chk({tg, " hsync = 0"}, r_o[t0][B_HS], 0);
    chk({tg, " cburst = 0"}, r_o[t0][B_CB], 0);
    chk({tg, " rdy = 1"}, r_o[t0][B_RDY], 1);
    chk({tg, " aphi1 = 0"}, r_o[t0][B_A1], 0);
    chk({tg, " aphi2 = 0"}, r_o[t0][B_A2], 0);
    chk({tg, " cntd = 0"}, r_o[t0][B_CD], 0);
    chk({tg, " hphi1 = 1 (ring 00, H@1 start)"}, r_o[t0][B_H1], 1);
    chk({tg, " hphi2 = 0"}, r_o[t0][B_H2], 0);
    chk({tg, " clkhi = 1"}, r_o[t0][B_CK], 1);
    chk({tg, " ce = 0"}, r_o[t0][B_CE], 0);
    chk({tg, " hmove_lat = 0"}, r_hl[t0], 0);
    chk({tg, " blk = 1"}, r_o[t0][B_BLK], 1);
    chk({tg, " syn = vsync"}, r_o[t0][B_SYN], r_vs[t0]);
  endtask

  task automatic t5_reset();
    int t_r, o2;
    vmode = 4; fp = -1; rs_off = -1; rst_off = -1;
    ws_off = 2*LINE + 6*5 + 6;        // WSYNC at c = 5 of line 2 (rdy low until line 3)
    hm_off = 2*LINE + 6*2 + 6;        // HMOVE at c = 2 (comb latch set in line 2)
    run_reset();
    reset_state("T5 after power-on rst", 1);
    reset_state("T5 first reset tick", 0);
    for (int vm = 0; vm < 2; vm++) ;
    run_to(1000);
    run_to(O1 + 2*LINE + 300);        // mid line 2: comb latch set, rdy low
    chk("T5 setup: rdy low before the mid-line reset", r_o[T-1][B_RDY], 0);
    t_r = T;
    step(1); step(1);                 // reset in mid-line
    reset_state("T5 mid-line rst", t_r + 1);
    ws_off = -1; hm_off = -1;
    o2 = O1;                          // first origin after the first reset; the new one is the next SHB rise
    O1 = -1;
    run_to(T + 1600);
    chk("T5 origin found after the mid-line reset", (O1 >= 0), 1);
    if (O1 >= 0) begin
      check_line("T5 first line after mid-line rst (no comb)", O1, 0, LINE, 0);
      check_line("T5 second line after mid-line rst (no comb)", O1 + LINE, 0, LINE, 0);
      for (int tt = t_r + 1; tt < O1 + 2*LINE; tt++) chk($sformatf("T5 rdy high after reset, T %0d", tt - t_r), r_o[tt][B_RDY], 1);
    end
    hm_off = -1; ws_off = -1; fp = -1; o2 = 0;
  endtask

  initial begin
    for (int vm = 0; vm < 5; vm++) t1_free(vm);
    qk = $test$plusargs("quick") ? 7 : 1;   // +quick: every 7th c and a thin T2 sweep (mutant runs only; the logged run is the full one)
    for (c = 0; c < 76; c += qk) t1_comb(c);
    for (int pp = 0; pp < 4; pp++) for (int ck = 0; ck < 2; ck++)
      for (int qi = 0; qi < 3; qi++) for (int dv = 0; dv < 16; dv += qk) begin
        int qq; qq = (qi == 0) ? 0 : (qi == 1) ? 31 : 50;
        t2_start(pp, ck, st[qq], dv);
      end
    $display("REPORT [4.2] first origin after a forced start: Phi0 still high in the origin tick (falls one tick late) in %0d of 384 start states; from the second origin it is asserted to fall at 6k", lag_cases);
    for (c = 0; c < 76; c += qk) t3_wsync(c);
    if (qk > 1) t3_wsync(75);
    for (c = 0; c < 75; c += qk) t3_rsync(c);
    t3_rsync75();
    t5_reset();
    if (errs == 0) $display("PASS %0d checks", nchk); else $display("FAIL: %0d of %0d checks", errs, nchk);
    $finish;
  end
endmodule
