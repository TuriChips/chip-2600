// Testbench T10 (object position counter): tia_objpos. Spec: docs/spec.md 4.1 (counter), 6.5 (decode matrices, NUSIZ table, "Object clock"), 4.3 (C5/C6).
// Ports (current RTL): clk rst cc motck ec res lock_in resmp nusiz[2:0] -> q[5:0] (q[0]=Q1) start_main start_copy (adv/st outputs not used here).
// One bench "update" `upd(motck, ec, res, rst)` = the cc=1 tick with those inputs (the next edge is the colour-clock update) followed by the cc=0 tick.
// Spec 6.5 "Object clock": the position counter steps once per 4 advances (period 160); a visible update with no extra pulse = 1 advance,
// HBLANK without pulse = 0, an extra pulse in a visible update = 2 advances and 0 in the next update (net 0). So `step()` here = 4 visible updates.
// Spec 6.5 RES vs an advance: the update of the colour clock in which the RES level opens resets (reset wins), and the next update's
// advance is lost too (window overlap), so counting restarts one update after the RES: `after_res()`.
// Expected values come from the spec only: the counter sequence is generated here from the 4.1 rule (new Q1 = XNOR(Q5,Q6)),
// the decode states from the 6.5 matrix, the copy enables from the 6.5 NUSIZ table (offsets +16/+32/+64 -> counts 3/7/15).
// ERR (111111) is not reachable from 000000 by counting, so the bench deposits it into dut.qr (as tb_tia_objpos does).
// Out of scope (spec 6.5 [check], turichips#48): landing delay (tests/random/run_tia_objpos.py), start pipelines, scanner-side rules, RESMP lock.
`timescale 1ns/1ps
module tb_objpos;
  logic clk = 0, rst = 0, cc = 0, motck = 0, ec = 0, res = 0; logic [2:0] nusiz = 0;
  wire [5:0] q; wire sm, sc;
  tia_objpos dut (.clk(clk), .rst(rst), .cc(cc), .motck(motck), .ec(ec), .res(res), .lock_in(1'b0), .resmp(1'b0), .nusiz(nusiz), .q(q), .start_main(sm), .start_copy(sc),
    .adv1(), .adv2(), .stA(), .stB(), .mainA(), .mainB());
  always #5 clk = ~clk;
  int errs = 0, nchk = 0;
  logic [5:0] seq [0:39];
  // spec 6.5 table, written independently of the RTL: offset list per NUSIZ code, as colour clocks
  function automatic logic copy_at(input logic [2:0] n, input int cnt);
    int off; off = 4 * (cnt + 1);              // 6.5: copy at count c starts at 4*(c+1) colour clocks after the main copy
    case (n)
      3'b001: return off == 16;
      3'b010: return off == 32;
      3'b011: return off == 16 || off == 32;
      3'b100: return off == 64;
      3'b110: return off == 32 || off == 64;
      default: return 0;                        // 000, 101, 111: none
    endcase
  endfunction
  task automatic chk(input string name, input logic [5:0] eq, input logic esm, input logic esc);
    nchk++;
    if (q !== eq || sm !== esm || sc !== esc) begin
      errs++; $display("FAIL %s: q=%b sm=%b sc=%b expected q=%b sm=%b sc=%b", name, q, sm, sc, eq, esm, esc);
    end
  endtask
  // one colour-clock update with the given inputs, sampled after its cc=0 tick
  task automatic upd(input logic mk, e, rs, r);
    @(negedge clk); cc = 1; motck = mk; ec = e; res = rs; rst = r; @(posedge clk); #1;
    @(negedge clk); cc = 0; motck = 0; ec = 0; res = 0; rst = 0; @(posedge clk); #1;
  endtask
  // legacy-shaped helper: tick(r, s, rs): s = one count step (4 visible updates), rs = RES strobe in the first update, r = rst in the first update
  task automatic tick(input logic r, s, rs);
    if (!s && !r && !rs) upd(0, 0, 0, 0);               // an update with no advance (HBLANK, no pulse)
    else begin upd(s, 0, rs, r); if (s) repeat (3) upd(1, 0, 0, 0); end
  endtask
  task automatic after_res(); upd(1, 0, 0, 0); endtask   // the update after a RES: its advance is lost (6.5 RES vs an advance)
  task automatic clear(); upd(0, 0, 0, 1); upd(1, 0, 0, 0); endtask  // rst = RES in HBLANK (spec 5): first visible update releases the hold, 0 advances
  task automatic goto_count(input int n); clear(); for (int i = 0; i < n; i++) tick(0, 1, 0); endtask

  initial begin
    // sequence from the 4.1 rule
    seq[0] = 6'b000000;
    for (int i = 1; i < 40; i++) seq[i] = {seq[i-1][4:0], ~(seq[i-1][4] ^ seq[i-1][5])};
    // spec 6.5 decode states, hard-coded as a cross-check of the generated sequence (Q1..Q6 as q[0..5])
    // Q1..Q6 = 101101 -> q = 6'b101101 reversed
    if (seq[3] !== 6'b000111 || seq[7] !== 6'b111101 || seq[15] !== 6'b100111 || seq[39] !== 6'b101101) begin
      $display("FAIL bench-seq: generated states at 3/7/15/39 differ from the 6.5 matrix"); errs++;
    end
    // (the matrix lists Q1..Q6; q[0]=Q1 so the literal is the reverse; verified below by the decode checks on the DUT)
    @(negedge clk); clear();
    chk("after rst", 6'b0, 0, 0);

    // A: full sequence, 3 periods, every NUSIZ code at every count: q, start_main, start_copy
    for (int n = 0; n < 8; n++) begin
      nusiz = n[2:0]; clear();
      for (int p = 0; p < 3; p++) for (int c = 0; c < 40; c++) begin
        chk($sformatf("seq nusiz=%b period=%0d count=%0d", nusiz, p, c), seq[c], c == 39, copy_at(nusiz, c));
        tick(0, 1, 0);
      end
      chk($sformatf("after 120 steps nusiz=%b", nusiz), 6'b0, 0, 0);
    end
    // the matrix rows by label (Q1..Q6 string order): state 101101 at 39, copies at 3/7/15
    nusiz = 3'b011; goto_count(3);  chk("count 3 = Q1..Q6 111000 (+16), nusiz 011", {1'b0,1'b0,1'b0,1'b1,1'b1,1'b1}, 0, 1);
    nusiz = 3'b011; goto_count(7);  chk("count 7 = Q1..Q6 101111 (+32), nusiz 011", {1'b1,1'b1,1'b1,1'b1,1'b0,1'b1}, 0, 1);
    nusiz = 3'b110; goto_count(15); chk("count 15 = Q1..Q6 111001 (+64), nusiz 110", {1'b1,1'b0,1'b0,1'b1,1'b1,1'b1}, 0, 1);
    nusiz = 3'b000; goto_count(39); chk("count 39 = Q1..Q6 101101, nusiz 000", {1'b1,1'b0,1'b1,1'b1,1'b0,1'b1}, 1, 0);

    // B: no start at the neighbours of each decode state is covered by A; period exactly 40 from 000000
    nusiz = 0; clear();
    for (int i = 0; i < 40; i++) begin tick(0, 1, 0); if (i < 39 && q === 6'b0) begin errs++; $display("FAIL period: back at 000000 after %0d steps", i+1); end end
    chk("period 40", 6'b0, 0, 0);

    // C: step = 0 holds, in every state of the period, for 3 clocks, with every nusiz
    for (int c = 0; c < 40; c++) begin
      nusiz = c[2:0]; goto_count(c);
      for (int k = 0; k < 3; k++) begin tick(0, 0, 0); chk($sformatf("hold count=%0d clk=%0d", c, k), seq[c], c == 39, copy_at(nusiz, c)); end
    end

    // D: res clears that clock and wins over step; from every state
    for (int c = 0; c < 40; c++) begin
      nusiz = 3'b011; goto_count(c); upd(0, 0, 1, 0); chk($sformatf("res motck=0 count=%0d", c), 6'b0, 0, 0);
      goto_count(c);                 upd(1, 0, 1, 0); chk($sformatf("res motck=1 count=%0d", c), 6'b0, 0, 0);
      after_res(); chk($sformatf("advance after res is lost count=%0d", c), 6'b0, 0, 0);
      repeat (3) upd(1, 0, 0, 0); chk($sformatf("3 advances after res count=%0d", c), 6'b0, 0, 0);
      upd(1, 0, 0, 0); chk($sformatf("4th advance after res count=%0d", c), seq[1], 0, 0);   // counting resumes from 000000
    end

    // E: rst clears, from every state, with and without step
    for (int c = 0; c < 40; c++) begin
      goto_count(c); tick(1, 0, 0); chk($sformatf("rst count=%0d", c), 6'b0, 0, 0);
      goto_count(c); upd(1, 0, 0, 1); chk($sformatf("rst+motck count=%0d", c), 6'b0, 0, 0);
      goto_count(c); upd(1, 0, 1, 1); chk($sformatf("rst+motck+res count=%0d", c), 6'b0, 0, 0);
    end

    // F: ERR 111111 -> 000000 on the next step; no starts in ERR; step=0 holds ERR; res/rst clear it
    for (int n = 0; n < 8; n++) begin
      nusiz = n[2:0];
      clear(); @(negedge clk); dut.qr = 6'b111111; #1;
      chk($sformatf("ERR forced nusiz=%b", nusiz), 6'b111111, 0, 0);
      tick(0, 0, 0); chk($sformatf("ERR holds nusiz=%b", nusiz), 6'b111111, 0, 0);
      tick(0, 1, 0); chk($sformatf("ERR step nusiz=%b", nusiz), 6'b0, 0, 0);
      tick(0, 1, 0); chk($sformatf("ERR then step nusiz=%b", nusiz), seq[1], 0, 0);
    end
    @(negedge clk); dut.qr = 6'b111111; #1; upd(1, 0, 1, 0); chk("ERR res", 6'b0, 0, 0);
    @(negedge clk); dut.qr = 6'b111111; #1; upd(1, 0, 0, 1); chk("ERR rst", 6'b0, 0, 0);
    @(negedge clk); dut.qr = 6'b111111; #1; upd(1, 0, 1, 0); chk("ERR motck+res", 6'b0, 0, 0);

    // H: after rst the object clock is as after a RES in HBLANK (spec 5, #164): counter 0, ring 0, no hold. HBLANK extra pulses are advances
    //    (spec 6.5 Object clock: n in HBLANK = 1 if an extra pulse falls in n; #266 "those pulses count"), 4 advances per count.
    nusiz = 0; upd(0, 0, 0, 1); repeat (5) upd(0, 1, 0, 0); chk("H after rst: 5 HBLANK pulses = 5 advances, count 1", seq[1], 0, 0);
    upd(1, 0, 0, 0); chk("H after rst: first visible update, 6 advances, count 1", seq[1], 0, 0);
    repeat (3) upd(1, 0, 0, 0); chk("H after rst: 3 more visible, 9 advances, count 2", seq[2], 0, 0);
    upd(1, 0, 0, 0); chk("H after rst: 10 advances, count 2", seq[2], 0, 0);

    // G: advance counting (spec 6.5 Object clock): HBLANK without pulse = 0 advances, HBLANK pulse = 1, visible = 1, visible pulse = 2 then 0
    nusiz = 0; clear();
    repeat (20) upd(0, 0, 0, 0); chk("G HBLANK, no pulse: 20 updates, no advance", 6'b0, 0, 0);
    repeat (3) upd(0, 1, 0, 0); chk("G HBLANK pulses: 3 advances, no count yet", 6'b0, 0, 0);
    upd(0, 1, 0, 0); chk("G HBLANK pulses: 4th advance steps the counter", seq[1], 0, 0);
    clear(); repeat (3) upd(1, 0, 0, 0); upd(0, 0, 0, 0); chk("G 3 visible + HBLANK update: 3 advances", 6'b0, 0, 0);
    upd(1, 0, 0, 0); chk("G 4th visible advance steps", seq[1], 0, 0);
    clear(); upd(1, 1, 0, 0); chk("G visible pulse: 2 advances", 6'b0, 0, 0);
    upd(1, 0, 0, 0); chk("G update after the pulse: 0 advances", 6'b0, 0, 0);
    upd(1, 0, 0, 0); chk("G 3rd advance: no count yet", 6'b0, 0, 0);
    upd(1, 0, 0, 0); chk("G 4th advance (pulse = net 0 motion) steps", seq[1], 0, 0);
    clear(); upd(1, 0, 0, 0); upd(1, 1, 0, 0); upd(1, 0, 0, 0); chk("G 1+2+0 = 3 advances", 6'b0, 0, 0);
    upd(1, 0, 0, 0); chk("G 1+2+0+1 = 4 advances steps", seq[1], 0, 0);
    clear(); repeat (2) upd(1, 0, 0, 0); upd(1, 1, 0, 0); chk("G 1+1+2 = 4 advances in 3 updates steps (pulse carries 2)", seq[1], 0, 0);
    upd(1, 0, 0, 0); chk("G update after the pulse adds 0: still count 1", seq[1], 0, 0);
    repeat (3) upd(1, 0, 0, 0); chk("G 3 more advances: not yet count 2", seq[1], 0, 0); upd(1, 0, 0, 0); chk("G 4th more advance: count 2", seq[2], 0, 0);
    // hold mid-phase: 2 advances, 5 idle updates, 2 more
    clear(); repeat (2) upd(1, 0, 0, 0); repeat (5) upd(0, 0, 0, 0); chk("G idle updates hold the ring phase", 6'b0, 0, 0);
    upd(1, 0, 0, 0); chk("G ring phase kept: 3 advances", 6'b0, 0, 0); upd(1, 0, 0, 0); chk("G ring phase kept: 4th steps", seq[1], 0, 0);
    // a RES in HBLANK resets the counter; HBLANK extra pulses after the window count as advances (spec 6.5 #266 "those pulses count").  6 pulses,
    // of which at most the 2 belonging to the window (s, s + 1) are lost: 4..6 advances = count 1 either way
    clear(); repeat (7) upd(1, 0, 0, 0); upd(0, 0, 1, 0); repeat (6) upd(0, 1, 0, 0); chk("G RES in HBLANK: later pulses count, 4-6 advances = count 1", seq[1], 0, 0);
    clear(); repeat (7) upd(1, 0, 0, 0); upd(0, 0, 1, 0); repeat (3) upd(0, 0, 0, 0); repeat (4) upd(0, 1, 0, 0); chk("G RES in HBLANK, window passed, 4 pulses = count 1", seq[1], 0, 0);
    clear(); repeat (2) upd(1, 0, 0, 0); upd(0, 0, 0, 1); repeat (3) upd(0, 0, 0, 0); repeat (4) upd(0, 1, 0, 0); chk("G rst, 3 idle, 4 pulses = count 1", seq[1], 0, 0);

    // I: RES and rst clear the ÷4 ring too (spec 6.5 landing: the first step after a RES is 4 advances away whatever the ring held before)
    for (int ph = 1; ph < 4; ph++) begin
      clear(); repeat (ph) upd(1, 0, 0, 0);                        // ring dirty: ph advances since the last count
      upd(1, 0, 1, 0); after_res(); repeat (3) upd(1, 0, 0, 0); chk($sformatf("I RES after %0d advances: 3 advances after the lost one, still 0", ph), 6'b0, 0, 0);
      upd(1, 0, 0, 0); chk($sformatf("I RES after %0d advances: 4th steps", ph), seq[1], 0, 0);
      clear(); repeat (ph) upd(1, 0, 0, 0);
      upd(0, 0, 0, 1); upd(1, 0, 0, 0); repeat (3) upd(1, 0, 0, 0); chk($sformatf("I rst after %0d advances: 3 advances after the lost one, still 0", ph), 6'b0, 0, 0);
      upd(1, 0, 0, 0); chk($sformatf("I rst after %0d advances: 4th steps", ph), seq[1], 0, 0);
    end

    if (errs == 0) $display("PASS tb_objpos (%0d checks)", nchk); else $display("FAIL: %0d of %0d checks", errs, nchk);
    $finish;
  end
endmodule
