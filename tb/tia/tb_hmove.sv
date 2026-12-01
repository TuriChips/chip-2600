// Testbench T6 (HMOVE): tia_hmove. Spec: docs/spec.md 6.6 (mechanism, Result, MVT numbering k = c + 1), 5 (reset: counter 15, NOR2 = 1, L = 0).
// Ports: clk rst hphi1 hphi2 hmove_s hmp0 hmp1 hmm0 hmm1 hmbl -> ec[4:0] = {bl,m1,m0,p1,p0}, cnt, sec.
// Time: CLK index n from the 4.1 origin; HPHI2 high in CLK 4m, HPHI1 in CLK 4m+2 (4.2). ec is read at the end of each CLK.
// Strobe for a write in CPU cycle c: hmove_s high for the one CLK 3c+3 (spec 6.6: "caught" at 3c+3). HMxx rewrite for MVT write cycle k: hm changes at CLK 3(k-1)+3.
// Expected values come from the spec only (no RTL, no ref/tia_hmove.py): count HM^8; first pulse = D+8, D = first HPHI1 CLK (== 2 mod 4) >= 3c+3,
// then every 4 CLK (c = 2: 18, 22, ...; SEC is sampled at D+4 = 14, 18 for c = 3, 10 for c = 0/1, as 6.6 lists). Race band and jam: 6.6 "MVT" item.
// Not tested: a second HMOVE during a pass (6.6 [check]); how a pulse combines with MOTCK (6.5).
`timescale 1ns/1ps
module tb_hmove;
  localparam int NCLK = 5*228;
  logic clk = 0, rst = 0, hphi1 = 0, hphi2 = 0, hmove_s = 0;
  logic [3:0] hm [5];            // 0 p0, 1 p1, 2 m0, 3 m1, 4 bl
  wire [4:0] ec; wire [3:0] cnt; wire sec;
  tia_hmove dut (.clk(clk), .rst(rst), .hphi1(hphi1), .hphi2(hphi2), .hmove_s(hmove_s),
                 .hmp0(hm[0]), .hmp1(hm[1]), .hmm0(hm[2]), .hmm1(hm[3]), .hmbl(hm[4]), .ec(ec), .cnt(cnt), .sec(sec));
  always #5 clk = ~clk;
  int errs = 0, nchk = 0;
  logic pl [5][NCLK];            // pulse seen at CLK n for object o

  function automatic int dclk(input int c);  // first HPHI1 CLK (== 2 mod 4) at or after the strobe CLK 3c+3
    int w; w = 3*c + 3; while (w % 4 != 2) w++; return w;
  endfunction
  function automatic int cnt_range(input int o, input int lo, input int hi);
    int s; s = 0; for (int n = lo; n < hi; n++) s += pl[o][n]; return s;
  endfunction
  task automatic fail(input string m); errs++; $display("FAIL %s", m); endtask
  task automatic chk_int(input string m, input int got, input int exp);
    nchk++; if (got !== exp) fail($sformatf("%s: got %0d expected %0d", m, got, exp));
  endtask

  // Run one scenario from reset. c < 0: no strobe. rw: up to 3 rewrites of object 0 {k, newhm}. rstn: if >= 0, rst for 2 CLK at that CLK.
  int nrw = 0; int rk [3]; logic [3:0] rh [3]; logic [3:0] h0 [5];
  task automatic run(input int c, input int rstn);
    rst = 1; hphi1 = 0; hphi2 = 0; hmove_s = 0; for (int o = 0; o < 5; o++) hm[o] = h0[o];
    repeat (8) @(negedge clk);
    rst = 0;
    for (int n = 0; n < NCLK; n++) begin
      hphi2 = (n % 4 == 0); hphi1 = (n % 4 == 2);
      hmove_s = (c >= 0 && n == 3*c + 3);
      for (int i = 0; i < nrw; i++) if (n == 3*rk[i]) hm[0] = rh[i];
      rst = (rstn >= 0 && (n == rstn || n == rstn + 1));
      #4;
      for (int o = 0; o < 5; o++) pl[o][n] = ec[o];
      @(negedge clk);
    end
    hmove_s = 0; hphi1 = 0; hphi2 = 0;
  endtask

  // expected pulse train check for object o: n pulses starting at first, spacing 4, and nothing else in the whole run
  task automatic chk_train(input string m, input int o, input int n, input int first);
    int bad; bad = 0; nchk++;
    for (int t = 0; t < NCLK; t++) begin
      logic e; e = (n > 0 && t >= first && t <= first + 4*(n-1) && (t - first) % 4 == 0);
      if (pl[o][t] !== e) bad++;
    end
    if (bad) fail($sformatf("%s obj %0d: pulse train differs at %0d CLK (expected %0d pulses from CLK %0d every 4; saw %0d pulses, first at %0d)",
                            m, o, bad, n, first, cnt_range(o, 0, NCLK), first_pulse(o)));
  endtask
  function automatic int first_pulse(input int o);
    for (int t = 0; t < NCLK; t++) if (pl[o][t]) return t;
    return -1;
  endfunction

  logic [3:0] hs [5]; int nk [3]; logic [3:0] nh [3];
  initial begin
    for (int i = 0; i < 3; i++) begin nk[i] = 0; nh[i] = 0; end
    @(negedge clk);
    // A: after rst with no HMOVE: no pulses over 5 lines, for HM = 0..15 (HM = 8 and others alike), objects with different HM
    for (int h = 0; h < 16; h++) begin
      for (int o = 0; o < 5; o++) hs[o] = (h + o) & 15;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 0; run(-1, -1);
      for (int o = 0; o < 5; o++) chk_train($sformatf("A no HMOVE after rst, HM=%0d", hs[o]), o, 0, 0);
    end
    // B: every HM 0..15 on every object (hm_o = h + o), strobe in every write cycle c = 0..75: HM^8 pulses, timing from 6.6
    for (int c = 0; c < 76; c++)
      for (int h = 0; h < 16; h++) begin
        for (int o = 0; o < 5; o++) hs[o] = (h + o) & 15;
        for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 0; run(c, -1);
        for (int o = 0; o < 5; o++) chk_train($sformatf("B c=%0d HM=%0d", c, hs[o]), o, hs[o] ^ 8, dclk(c) + 8);
      end
    // B2: the standard strobe STA WSYNC; STA HMOVE (c = 2): pulses at CLK 18, 22, ..., 18 + 4(n-1); the 15th at 74
    for (int h = 0; h < 16; h++) begin
      for (int o = 0; o < 5; o++) hs[o] = h;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 0; run(2, -1);
      chk_train($sformatf("B2 standard c=2 HM=%0d", h), 0, h ^ 8, 18);
      chk_int($sformatf("B2 c=2 HM=%0d last pulse CLK", h), (h ^ 8) > 0 ? first_pulse(0) + 4*((h ^ 8) - 1) : 18, (h ^ 8) > 0 ? 18 + 4*((h ^ 8) - 1) : 18);
    end
    // C: first pulse at the first HPHI1 sample of SEC +4: c = 0/1 -> 14 (SEC sampled at 10), c = 2 -> 18 (14), c = 3 -> 22 (18)
    for (int c = 0; c < 4; c++) begin
      for (int o = 0; o < 5; o++) hs[o] = 7;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 0; run(c, -1);
      chk_int($sformatf("C c=%0d first pulse CLK", c), first_pulse(0), (c < 2) ? 14 : (c == 2) ? 18 : 22);
    end
    // D: rewrite race (6.6 MVT item): STA WSYNC; STA HMOVE (c = 2), HM 7 ($70) rewritten to 6 ($60) at MVT write cycle k.
    //    20..23: 14 pulses; 24: jam (a stuck latch: 57 pulses per line, 3 further lines checked); 25+: 15 pulses. Other objects (HM 7) unaffected.
    for (int k = 10; k <= 40; k++) begin
      for (int o = 0; o < 5; o++) hs[o] = 7;
      nk[0] = k; nh[0] = 6;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 1; run(2, -1);
      for (int o = 1; o < 5; o++) chk_train($sformatf("D k=%0d untouched obj", k), o, 15, 18);
      if (k == 24) begin
        for (int l = 2; l <= 4; l++) chk_int($sformatf("D k=24 jam, pulses in line %0d", l), cnt_range(0, 228*l-228, 228*l), 57);
      end else if (k >= 20 && k <= 23) chk_train($sformatf("D k=%0d race band", k), 0, 14, 18);
      else if (k >= 25) chk_train($sformatf("D k=%0d after the 15th match", k), 0, 15, 18);
      else chk_train($sformatf("D k=%0d early rewrite to 6", k), 0, 14, 18);
    end
    // E: hmove-stuck-latch: HM $70 rewritten to $00 at k = 19 jams: 57 pulses per line from the jam on
    for (int o = 0; o < 5; o++) hs[o] = 7;
    nk[0] = 19; nh[0] = 0;
    for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 1; run(2, -1);
    for (int l = 2; l <= 4; l++) chk_int($sformatf("E stuck $00 k=19, pulses in line %0d", l), cnt_range(0, 228*l-228, 228*l), 57);
    for (int o = 1; o < 5; o++) chk_train("E untouched obj", o, 15, 18);
    // F: hmove-stuck-release: after the jam only nibble 8 ($80, HM^7 = 15 = the resting count) frees the latch; any other nibble keeps it
    for (int r = 0; r < 16; r++) begin
      for (int o = 0; o < 5; o++) hs[o] = 7;
      nk[0] = 19; nh[0] = 0; nk[1] = 40; nh[1] = r;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 2; run(2, -1);
      if (r == 8) begin
        chk_int("F release by nibble 8: line 2", cnt_range(0, 228, 456), 0);
        chk_int("F release by nibble 8: line 4", cnt_range(0, 3*228, 4*228), 0);
        chk_int("F release by nibble 8: no pulse after CLK 140", cnt_range(0, 140, NCLK), 0);
      end else begin
        for (int l = 2; l <= 4; l++) chk_int($sformatf("F nibble %0d keeps latch, pulses in line %0d", r, l), cnt_range(0, 228*l-228, 228*l), 57);
      end
    end
    // G: HMCLR (all HM = 0) after a pass: no new pulses. Before a strobe: HM = 0 pulses 8. During a pass: HM 7 -> 0 at k 5..19 jams like E.
    for (int o = 0; o < 5; o++) hs[o] = 0;
    for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 0; run(2, -1);
    for (int o = 0; o < 5; o++) chk_train("G HMCLR before HMOVE (HM=0): 8 pulses", o, 8, 18);
    for (int k = 26; k <= 60; k += 7) begin   // after the 15th pulse (CLK 74): nothing changes
      for (int o = 0; o < 5; o++) hs[o] = 7;
      nk[0] = k; nh[0] = 0;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 1; run(2, -1);
      chk_train($sformatf("G HMCLR after the pass k=%0d", k), 0, 15, 18);
      chk_int($sformatf("G HMCLR after the pass k=%0d: line 3 empty", k), cnt_range(0, 456, 684), 0);
    end
    // HMCLR during the pass: HM 7 -> 0 at MVT cycle k. Before the counter has passed 7 (k <= 15, the HM = 0 match is still ahead) it is a plain HM = 0 pass: 8 pulses.
    // Once it has passed (k = 16..24, last cycle before the 15th match; k = 19 is hmove-stuck-latch) the latch jams: 57 pulses per line. k >= 25: after the pass, 15 pulses.
    for (int k = 5; k <= 26; k++) begin
      for (int o = 0; o < 5; o++) hs[o] = 7;
      nk[0] = k; nh[0] = 0;
      for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 1; run(2, -1);
      if (k <= 15) chk_train($sformatf("G HMCLR during the pass k=%0d (before 7)", k), 0, 8, 18);
      else if (k <= 24) for (int l = 2; l <= 4; l++) chk_int($sformatf("G HMCLR during the pass k=%0d: jam, line %0d", k, l), cnt_range(0, 228*l-228, 228*l), 57);
      else chk_train($sformatf("G HMCLR during the pass k=%0d (after)", k), 0, 15, 18);
      for (int o = 1; o < 5; o++) chk_train("G HMCLR during the pass: untouched obj", o, 15, 18);
    end
    // H: rst clears a jam (6.6 L = 0 and NOR2 = 1, counter 15): jam as in E, rst at CLK 300; then nothing
    for (int o = 0; o < 5; o++) hs[o] = 7;
    nk[0] = 19; nh[0] = 0;
    for (int i = 0; i < 5; i++) h0[i] = hs[i]; for (int i = 0; i < 3; i++) begin rk[i] = nk[i]; rh[i] = nh[i]; end nrw = 1; run(2, 300);
    chk_int("H after jam: line 1 jammed", cnt_range(0, 228, 300), 18);
    chk_int("H rst releases the jam: no pulses from CLK 304", cnt_range(0, 304, NCLK), 0);
    if (errs == 0) $display("PASS %0d checks", nchk); else $display("FAIL: %0d of %0d checks", errs, nchk);
    $finish;
  end
endmodule
