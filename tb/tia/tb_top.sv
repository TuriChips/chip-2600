// Testbench T11 (TIA top level, spec 4.3 C1-C6) and the T6 visible-region pulse cases (spec 6.5 "Object clock", 8.2).  Owner: Titus.
// DUT: module `tia` (spec 2.1 ports only).  Everything is judged from the ports; expected values come from the spec, not the RTL.
//
// Tick convention (spec 4.3, "Inputs use the same timeline", chip-2600#183): "input value in tick t" = the value held from 0.1 ns after the
// clk edge that starts tick t until the edge that ends it (the DUT samples it at that ending edge); "output value in tick t" = the value 0.5 ns
// after the edge that starts tick t (registered outputs have updated, combinational outputs see tick t's inputs).  So phi2 = phi0 tick for
// tick (D3) and every write window opens at tick 6c+6.  C1: phi2 = (t mod 6) >= 3 from the line origin.
//
// Origin: the bench does not read any RTL state.  Spec 4.1 puts the first visible pixel (blk falls) at CLK 68 = tick 136 of a plain line,
// so the bench measures when blk first falls after rst and calls that tick 136.  Every scene resets, skips to the second origin
// after rst (so line 0 is a full line) and numbers ticks tt from there: line L = ticks 456*L ..., CPU cycle c of line L = cycle 76*L + c.
//
// Tests (name prefixes of the ok/FAIL lines):
//   C1   phi0 = (t mod 6) >= 3 (D3: phi2 = phi0) in every scene without RSYNC
//   CS   all 16 cs values: a COLUBK write and a read take effect only for cs = 0010 (spec 2.1, 4.3 ruling 1); d_oe only when selected
//   C2   bus junk while phi2 = 0 (selected, R/W = 0, COLUBK address, other data) changes nothing; data/address are the tick 6c+5 values
//   C4   COLUBK from tick 6c+6 (not 6c+5) for every write cycle c = 22..74
//   C3   strobes as 3-tick levels through the top: WSYNC c = 0, 1, 74, 75 (rdy), RSYNC c = 40 (new origin at tick 6c+12),
//        HMOVE c = 0, 19, 20, 30, 73, 74, 75 (comb: blank ends at CLK 76 or 68), CXCLR c = 61 (collision read before/after)
//   DOE  d_oe = phi2 & R/W & select & read-map mask, in every tick, random bus, all addresses and cs values
//   C6   syn, blk, lum, col constant over both ticks of every colour clock, in busy random scenes
//   PER  object counter period = 160 advances: P0, M0 and BL sit at the same pixel on every line (RESxx at 7 cycles each)
//   T6M  one HMOVE pulse (HM = 9) and 15 pulses (HM = 7) in the visible region: a 1-px missile is swallowed, widened or clean
//   T6P  one pulse on a player (GRP0 = 0xB5 and 0x81), 1x: taken at the start decode and at bit 3 (state at x_e lost, state at x_e + 1 drawn twice), refused elsewhere (plain ticks)
//   T6R  RESM0 on an advance: the reset wins, the missile lands at s + 4 whatever pulse falls in the window
//   T5E  enable read latency (6.5, #345, #349): ENAMx/ENABL/VDELBL/GRP1 copy, visible, collision, HBLANK-held, seed 185 (`+t5e_only` runs just this, 40 s)
//   T5G  RESMPx output gate latency (6.5, #340, #440): M0 and M1, lock and release, visible, collision, HBLANK-held lock (`+t5g_only` runs just this, 10 s)
//   T5R  RES over a start in flight (6.5, #266): HBLANK RES with none in flight (no main copy on its line), over the blank-arm start (3 / 2), player due at s + 1 unchanged
`timescale 1ns/1ps
module tb_top;
  localparam OFF  = 1536;
  localparam NREC = 16384;
  localparam [3:0] SEL = 4'b0010;       // spec 2.1: CS0 = 0, CS1 = 1, CS2 = 0, CS3 = 0
  reg clk = 0, rst = 0, phi2 = 0, rw = 1;
  reg [3:0] cs = 4'b0001;
  reg [5:0] a = 0, inpt = 6'h3f;
  reg [7:0] d = 0;
  wire phi0, rdy, syn, blk;
  wire [1:0] d_out, d_oe;
  wire [2:0] lum;
  wire [3:0] col, aud0, aud1;
  tia dut (.clk(clk), .rst(rst), .phi0(phi0), .phi2(phi2), .cs(cs), .rw(rw), .a(a), .d_in(d), .d_out(d_out), .d_oe(d_oe),
           .rdy(rdy), .syn(syn), .blk(blk), .lum(lum), .col(col), .aud0(aud0), .aud1(aud1), .inpt(inpt));
  always #5 clk = ~clk;

  integer fails = 0, nchk = 0;
  task ck(input ok, input [8*80-1:0] msg);
    begin
      nchk = nchk + 1;
      if (!ok) begin fails = fails + 1; if (fails <= 80) $display("FAIL: %0s", msg); end
    end
  endtask

  // ---- recorded outputs / inputs, indexed tt + OFF ----
  reg       r_syn [0:NREC-1], r_blk [0:NREC-1], r_rdy [0:NREC-1], r_phi0 [0:NREC-1];
  reg [2:0] r_lum [0:NREC-1];
  reg [3:0] r_col [0:NREC-1];
  reg [1:0] r_doe [0:NREC-1], r_dout [0:NREC-1];
  reg       i_phi2 [0:NREC-1], i_rw [0:NREC-1];
  reg [3:0] i_cs [0:NREC-1];
  reg [5:0] i_a [0:NREC-1];

  // ---- bus operations by absolute CPU cycle (76*line + c) ----
  reg [1:0] op_k [0:1023];     // 0 none, 1 write, 2 read
  reg [3:0] op_cs [0:1023];
  reg [5:0] op_a [0:1023];
  reg [7:0] op_d [0:1023];
  integer mode = 0;            // 0 = operations, 1 = random bus
  integer junk_en = 0;         // 1 = while phi2 = 0 drive a selected write to COLUBK with data FE
  integer tk = 0;              // current tick, tt
  integer skip = 0;
  integer seed = 1;

  task clear_ops;
    integer i;
    begin for (i = 0; i < 1024; i = i + 1) begin op_k[i] = 0; op_cs[i] = SEL; op_a[i] = 0; op_d[i] = 0; end end
  endtask
  task W(input integer ca, input [5:0] ad, input [7:0] dt);
    begin op_k[ca] = 1; op_cs[ca] = SEL; op_a[ca] = ad; op_d[ca] = dt; end
  endtask
  task R(input integer ca, input [5:0] ad);
    begin op_k[ca] = 2; op_cs[ca] = SEL; op_a[ca] = ad; op_d[ca] = 8'h00; end
  endtask

  // write addresses (spec 6.1)
  localparam [5:0] A_VSYNC = 6'h00, A_VBLANK = 6'h01, A_WSYNC = 6'h02, A_RSYNC = 6'h03, A_NUSIZ0 = 6'h04, A_COLUP0 = 6'h06,
                   A_COLUPF = 6'h08, A_COLUBK = 6'h09, A_CTRLPF = 6'h0A, A_RESP0 = 6'h10, A_RESP1 = 6'h11, A_RESM0 = 6'h12,
                   A_RESBL = 6'h14, A_GRP0 = 6'h1B, A_GRP1 = 6'h1C, A_ENAM0 = 6'h1D, A_ENABL = 6'h1F, A_HMP0 = 6'h20,
                   A_HMM0 = 6'h22, A_NUSIZ1 = 6'h05, A_COLUP1 = 6'h07, A_RESM1 = 6'h13, A_ENAM1 = 6'h1E, A_HMOVE = 6'h2A, A_CXCLR = 6'h2C;

  integer rnd;
  task drive(input integer tt);
    integer ph, cy;
    begin
      ph = ((tt % 6) + 6) % 6;
      phi2 = (ph >= 3);                                     // C1
      if (mode == 1) begin
        rnd = $random(seed);
        if (rnd[0]) cs = SEL; else begin rnd = $random(seed); cs = rnd[3:0]; end
        rnd = $random(seed); rw = rnd[0];
        rnd = $random(seed); a = rnd[5:0];
        rnd = $random(seed); d = rnd[7:0];
      end else if (ph >= 3) begin
        cy = (tt - 3) / 6;
        if (tt >= 3 && cy < 1024 && op_k[cy] != 0) begin
          cs = op_cs[cy]; rw = (op_k[cy] == 2); a = op_a[cy]; d = op_d[cy];
        end else begin cs = 4'b0001; rw = 1; a = 0; d = 0; end
      end else if (junk_en) begin
        cs = SEL; rw = 0; a = A_COLUBK; d = 8'hFE;
      end else begin
        cs = 4'b0001; rw = 1; a = 0; d = 0;
      end
    end
  endtask

  task tick;
    begin
      @(posedge clk); #0.1; drive(tk); #0.4;
      r_syn[tk+OFF] = syn; r_blk[tk+OFF] = blk; r_rdy[tk+OFF] = rdy; r_phi0[tk+OFF] = phi0;
      r_lum[tk+OFF] = lum; r_col[tk+OFF] = col; r_doe[tk+OFF] = d_oe; r_dout[tk+OFF] = d_out;
      i_phi2[tk+OFF] = phi2; i_rw[tk+OFF] = rw; i_cs[tk+OFF] = cs; i_a[tk+OFF] = a;
      tk = tk + 1;
    end
  endtask

  // reset, then ticks tt = -skip ... nt-1
  task run_scene(input integer nt);
    begin
      rst = 1; drive(0);
      repeat (4) @(posedge clk);
      #1 rst = 0; tk = -skip; drive(tk);
      while (tk < nt) tick;
    end
  endtask

  // ---- calibration: first tick (counted from the first tick after rst falls) at which blk falls = tick 136 of the line ----
  integer origin_u;
  task calibrate;
    integer u, prev, found;
    begin
      clear_ops; mode = 0; junk_en = 0; skip = 0;
      rst = 1; drive(0); repeat (4) @(posedge clk);
      #1 rst = 0; tk = 0; drive(0);
      prev = 0; found = -1;
      for (u = 0; u < 1200 && found < 0; u = u + 1) begin
        @(posedge clk); #0.1; drive(tk); #0.4;
        if (prev == 1 && blk === 1'b0) found = u;
        prev = (blk === 1'b1);
        tk = tk + 1;
      end
      origin_u = found - 136;
      skip = (((origin_u % 456) + 456) % 456) + 456;
      $display("calibration: blk first falls %0d ticks after rst, origin %0d ticks after rst, scenes start %0d ticks after rst", found, origin_u, skip);
      ck(found >= 0, "calibration: blk never fell after rst");
    end
  endtask

  // ---- pixel helpers: pixel x of line L = colour clock 68 + x = ticks 2n, 2n+1 ----
  function integer ptick(input integer L, input integer x);
    ptick = 456 * L + 2 * (68 + x);
  endfunction
  function lit(input integer L, input integer x);   // missile/player/ball colour: lum 7 col 0 (COLUP = 0E)
    lit = (r_lum[ptick(L, x) + OFF] == 3'd7) && (r_col[ptick(L, x) + OFF] == 4'd0) && (r_blk[ptick(L, x) + OFF] === 1'b0);
  endfunction

  task setup_common;     // COLUP0 = COLUPF = 0E (lum 7), COLUBK = 0, NUSIZ0 = 0, CTRLPF = 0
    begin W(5, A_COLUP0, 8'h0E); W(6, A_COLUPF, 8'h0E); W(7, A_NUSIZ0, 8'h00); end
  endtask

  // first extra pulse colour clock for an HMOVE write in cycle c (spec 6.6 Result): the strobe is caught by the first HPHI1
  // (CLK = 2 mod 4) at or after w = 3c + 3, SEC is sampled 4 CLK later, the first pulse 4 CLK after that
  function integer first_pulse(input integer c);
    integer w, caught;
    begin w = 3 * c + 3; caught = w + (((2 - (w % 4)) + 4) % 4); first_pulse = caught + 8; end
  endfunction

  // ---- expected pixel row for object state = set, with extra pulses at pixels pl[] ----
  reg st  [0:511];          // object state by pixel (index x + 8 so x_e + 1 and x = -8 are in range)
  reg pl  [0:511];
  integer x, L, n, i;

  integer skip_lt = 0;   // pixels below this are not compared (line 0 before a RES lands: the counters free-run from rst, spec 5)
  task check_row(input integer line, input integer first_bit_x0, input [8*20-1:0] tag, input integer ctx1, input integer ctx2);
    // expected: out(x) = pl(x) ? st(x+1) : st(x); with the player first-bit rule when first_bit_x0 >= 0 and pl(x0)
    integer xx, bad; reg e;
    begin
      bad = 0;
      for (xx = 0; xx < 160; xx = xx + 1) begin
        e = pl[xx + 8] ? st[xx + 9] : st[xx + 8];
        if (first_bit_x0 >= 0 && xx == first_bit_x0 && pl[xx + 8]) e = st[xx + 8];
        if (xx >= skip_lt && lit(line, xx) !== e) bad = bad + 1;
        // C6 inside the same scene: the odd tick equals the even tick
        if (r_lum[ptick(line, xx) + OFF] !== r_lum[ptick(line, xx) + OFF + 1] || r_col[ptick(line, xx) + OFF] !== r_col[ptick(line, xx) + OFF + 1]) bad = bad + 1000000;
      end
      nchk = nchk + 1;
      if (bad != 0) begin
        fails = fails + 1;
        if (fails <= 80) begin
          $display("FAIL: %0s line %0d (a=%0d b=%0d) %0d pixel(s) differ, %0d C6 mismatch(es); lit now:", tag, line, ctx1, ctx2, bad % 1000000, bad / 1000000);
          $write("   got ");
          for (xx = 0; xx < 160; xx = xx + 1) if (lit(line, xx)) $write("%0d ", xx);
          $write("\n   exp ");
          for (xx = 0; xx < 160; xx = xx + 1) begin
            e = pl[xx + 8] ? st[xx + 9] : st[xx + 8];
            if (first_bit_x0 >= 0 && xx == first_bit_x0 && pl[xx + 8]) e = st[xx + 8];
            if (e) $write("%0d ", xx);
          end
          $write("\n");
        end
      end
    end
  endtask


  // ---- T5E scene (spec 6.5 "Enable read latency", chip-2600#345/#349) ----
  // kind: 0 ENAM0 on->off, 1 ENAM0 off->on, 2 ENABL on->off, 3 ENABL off->on, 4 VDELBL 0->1 (new 1, old 0: lit->dark), 5 VDELBL 1->0 (dark->lit),
  //       6 GRP1 write under VDELBL = 1, old 0->1 (dark->lit), 7 GRP1 write under VDELBL = 1, old 1->0 (lit->dark).
  // wid 8 or 1; pf = 1 puts PF on everywhere (collision scenes); rcyc = absolute RES cycle; tcyc = absolute test write cycle (-1 = none, object stays lit).
  //       8 ENAM1 on->off, 9 ENAM1 off->on (missile 1: RESM1, NUSIZ1 width, COLUP1, CXM1FB D7).
  function from_lit(input integer kind); from_lit = (kind == 0 || kind == 2 || kind == 4 || kind == 7 || kind == 8); endfunction
  function is_m(input integer kind); is_m = (kind < 2 || kind >= 8); endfunction
  task setup_e(input integer kind, input integer wid, input integer pf, input integer rcyc, input integer tcyc);
    reg [5:0] ta; reg [7:0] tdat;
    begin
      clear_ops; mode = 0; junk_en = 0; setup_common;
      if (kind < 2) begin
        W(7, A_NUSIZ0, wid == 8 ? 8'h30 : 8'h00); W(rcyc, A_RESM0, 8'h00);
        if (kind == 0) W(9, A_ENAM0, 8'h02); else W(9, A_ENAM0, 8'h00);
        ta = A_ENAM0; tdat = (kind == 0) ? 8'h00 : 8'h02;
      end else if (kind >= 8) begin
        W(4, A_COLUP1, 8'h0E); W(8, A_NUSIZ1, wid == 8 ? 8'h30 : 8'h00); W(rcyc, A_RESM1, 8'h00);
        if (kind == 8) W(9, A_ENAM1, 8'h02); else W(9, A_ENAM1, 8'h00);
        ta = A_ENAM1; tdat = (kind == 8) ? 8'h00 : 8'h02;
      end else begin
        W(8, A_CTRLPF, wid == 8 ? 8'h30 : 8'h00); W(rcyc, A_RESBL, 8'h00);
        case (kind)
          2: begin W(9, A_ENABL, 8'h02); ta = A_ENABL; tdat = 8'h00; end
          3: begin W(9, A_ENABL, 8'h00); ta = A_ENABL; tdat = 8'h02; end
          4: begin W(9, A_GRP1, 8'h00); W(10, A_ENABL, 8'h02); W(11, 6'h27, 8'h00); ta = 6'h27; tdat = 8'h01; end
          5: begin W(9, A_GRP1, 8'h00); W(10, A_ENABL, 8'h02); W(11, 6'h27, 8'h01); ta = 6'h27; tdat = 8'h00; end
          6: begin W(9, A_GRP1, 8'h00); W(10, A_ENABL, 8'h02); W(11, 6'h27, 8'h01); ta = A_GRP1; tdat = 8'h00; end
          default: begin W(9, A_ENABL, 8'h02); W(10, A_GRP1, 8'h00); W(11, A_ENABL, 8'h00); W(12, 6'h27, 8'h01); ta = A_GRP1; tdat = 8'h00; end
        endcase
      end
      if (pf != 0) begin W(13, 6'h0D, 8'hF0); W(14, 6'h0E, 8'hFF); W(15, 6'h0F, 8'hFF); end
      if (tcyc >= 0) W(tcyc, ta, tdat);
    end
  endtask

  task clear_sets;
    integer k; begin for (k = 0; k < 512; k = k + 1) begin st[k] = 0; pl[k] = 0; end end
  endtask

  // =========================================================================================================
  integer cc, cv, c2, t0, xe0, Xm, np, cres, cmv, j, pat, x0, k2, nsc, nbad;
  integer fall, expfall, ln, p;
  reg [7:0] cur;
  reg okv;

  // ------------------------------------------------------------------ T5E: enable read latency (spec 6.5, chip-2600#345, #349)
  // Pixel p of a line is colour clock 68 + p, and output(p) = EN(68 + p - 1) & geometry (6.5): a write in cycle c is new from clock 3c + 3 (4.3 C4), pixel
  // s = 3c - 65, so p <= s still sees the old EN and p >= s + 1 the new one.  Positions are measured in a baseline scene (the object kept lit), never assumed.
  //  (kinds 8, 9 = ENAM1, added after Beru's review of #438)
  //  (1) visible: width 8, lit set x0..x0+7, write at s = x0-3 .. x0+10, RES c = 40/41/42 (3 sub-cycle phases), all 8 kinds (M0, ball, VDELBL, GRP1 copy, both directions)
  //  (2) collision: width 1 against full PF (CXM0FB / CXBLPF D7, CXCLR on line 3): the pixel x0 is the only one, set iff it is lit
  //  (3) HBLANK: RES at c = 72 / 73 on line 1 starts the width-8 object at 155 / 158 so its ring is held lit through HBLANK; writes at c = 20..25 of line 3
  //  (4) the seed-185 case of 6.5: P1 and the ball held lit in HBLANK, GRP1 = $60 at line 3 c19 -> CXP1FB D6 stays 0
  task t5e_run;
    begin
      integer kind, rc, cw, s, x0, xs, wn, p, ca, hits, mm, enx, ntt, sdd, ok_c, mism;
      integer covp [0:9];
      reg [7:0] dv; reg want, enb, gm, fl;
      nsc = 0;
      for (kind = 0; kind < 10; kind = kind + 1) covp[kind] = 0;
      for (kind = 0; kind < 10; kind = kind + 1)
        for (rc = 40; rc < 43; rc = rc + 1) begin
          setup_e((kind >= 8) ? 8 : (kind < 2) ? 0 : 2, 8, 0, rc, -1); run_scene(4 * 456);
          x0 = -1; for (x = 159; x >= 0; x = x - 1) if (lit(3, x)) x0 = x;
          ck(x0 >= 0, "T5E baseline: object not found on line 3");
          if (x0 >= 0) for (cw = 0; cw < 76; cw = cw + 1) begin
            s = 3 * cw - 65;
            if (s >= x0 - 3 && s <= x0 + 10) begin
              setup_e(kind, 8, 0, rc, 228 + cw); run_scene(4 * 456);
              clear_sets; fl = from_lit(kind);
              for (p = x0; p < x0 + 8; p = p + 1) st[p + 8] = fl ? (p <= s) : (p >= s + 1);
              check_row(3, -1, "T5E visible", kind * 100 + rc, cw);
              if (s >= x0 && s <= x0 + 7) covp[kind] = covp[kind] + 1;
              nsc = nsc + 1;
            end
          end
        end
      for (kind = 0; kind < 10; kind = kind + 1) ck(covp[kind] >= 3, "T5E: write inside the lit span reached too few times for a kind");
      $display("T5E (1) visible pixel scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

      // (2) collision input
      nsc = 0;
      for (kind = 0; kind < 10; kind = kind + 1)
        for (rc = 40; rc < 43; rc = rc + 1) begin
          setup_e((kind >= 8) ? 8 : (kind < 2) ? 0 : 2, 1, 0, rc, -1); run_scene(4 * 456);
          x0 = -1; for (x = 159; x >= 0; x = x - 1) if (lit(3, x)) x0 = x;
          ck(x0 >= 0, "T5E baseline (width 1): object not found on line 3");
          if (x0 >= 0) for (cw = 0; cw < 76; cw = cw + 1) begin
            s = 3 * cw - 65;
            if (s >= x0 - 3 && s <= x0 + 3) begin
              setup_e(kind, 1, 1, rc, 228 + cw);
              W(228 + 2, A_CXCLR, 8'h00); R(304 + 10, (kind < 2) ? 6'h04 : (kind >= 8) ? 6'h05 : 6'h06);
              run_scene(5 * 456);
              fl = from_lit(kind);
              want = fl ? (x0 <= s) : (x0 >= s + 1);
              ck(r_dout[6 * (304 + 10) + 5 + OFF][1] === want, "T5E collision D7 differs from the one-colour-clock-late rule");
              nsc = nsc + 1;
            end
          end
        end
      $display("T5E (2) collision scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

      // (3) object held lit in HBLANK
      nsc = 0;
      for (kind = 0; kind < 10; kind = kind + 1)
        for (rc = 72; rc < 74; rc = rc + 1) begin
          setup_e((kind >= 8) ? 8 : (kind < 2) ? 0 : 2, 8, 0, 76 + rc, -1); run_scene(4 * 456);
          xs = 160; for (x = 159; x >= 100; x = x - 1) if (lit(3, x)) xs = x;
          wn = 0; for (x = 0; x < 40; x = x + 1) if (lit(3, x) && wn == x) wn = wn + 1;
          ck(xs < 160 && wn >= 1, "T5E baseline HBLANK: object not parked lit at the line end");
          for (cw = 20; cw <= 25; cw = cw + 1) begin
            setup_e(kind, 8, 0, 76 + rc, 228 + cw); run_scene(4 * 456);
            clear_sets; fl = from_lit(kind);
            for (p = 0; p < 160; p = p + 1) begin
              gm = (p >= xs) || (p < wn);
              enb = (68 + p - 1 >= 3 * cw + 3) ? !fl : fl;       // EN one colour clock before the pixel's clock
              st[p + 8] = gm && enb;
            end
            check_row(3, -1, "T5E HBLANK", kind * 100 + rc, cw);
            nsc = nsc + 1;
          end
        end
      $display("T5E (3) HBLANK-held scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

      // (4) seed 185 (chip-2600#345): NUSIZ1 = $87, CTRLPF = $DF, GRP1 = $87, ENABL = $C3, VDELBL = $F3, RESP1 line 1 c64, RESBL line 1 c73, GRP1 = $60 line 3 c19,
      // CXP1FB read at line 4 c16: D6 (P1.BL) stays 0.  Neighbouring write cycles are only printed.
      nsc = 0;
      for (cw = 17; cw <= 21; cw = cw + 1) begin
        clear_ops; mode = 0; junk_en = 0; setup_common;
        W(8, 6'h05, 8'h87); W(9, A_CTRLPF, 8'hDF); W(10, A_GRP1, 8'h87); W(11, A_ENABL, 8'hC3); W(12, 6'h27, 8'hF3);
        W(76 + 64, A_RESP1, 8'h00); W(76 + 73, A_RESBL, 8'h00);
        W(228 + cw, A_GRP1, 8'h60); R(304 + 16, 6'h03);
        run_scene(5 * 456);
        dv = {r_dout[6 * (304 + 16) + 5 + OFF], 6'h00};
        $display("   T5E (4) GRP1 = $60 at line 3 c%0d: CXP1FB D7 D6 = %b", cw, r_dout[6 * (304 + 16) + 5 + OFF]);
        if (cw == 19) ck(r_dout[6 * (304 + 16) + 5 + OFF][0] === 1'b0, "T5E seed 185: CXP1FB D6 set (ball seen without the read latency)");
        nsc = nsc + 1;
      end
      $display("T5E (4) seed-185 scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    end
  endtask


  // ------------------------------------------------------------------ T5G: RESMPx output gate latency (spec 6.5 "RESMPx output gate", chip-2600#340, #440)
  // The missile's output in colour clock n is ENAMx(n-1) & ~RESMPx(n-1): a RESMP0 write in cycle c (new from clock 3c + 3, pixel s = 3c - 65) gates the
  // missile from pixel s + 1 (lock 0 -> 1: lit -> dark; release 1 -> 0: dark -> lit), pixel s still sees the old RESMP0.  The lock reset is the other path
  // (no delay), so the scenes keep the write out of the lock window n, n + 1 of P0's main copy: P0 is far from M0 for the lock (kind 0), and the release
  // (kind 1) is written at s >= n + 2 = xP + 4 (RESMP0 = 1 in both n and n + 1, so on this line M0 draws from L = n + 4 = xP + 6, spec 6.5 "RESMP is a level
  // gate"), xP = P0's first pixel measured in a baseline scene (GRP0 = $FF, M0 dark under RESMP0 = 1).  Other positions are measured the same way.
  //  kinds 0, 1: M0; kinds 2, 3: M1 (RESM1, NUSIZ1, COLUP1, RESMP1, CXM1FB).  Even kind: lock 0 -> 1 (M from RESMx at c = rc); odd kind: release 1 -> 0 (RESMP0 = 1 held from line 1, released in HBLANK of line 3 in the baseline)
  //  (1) visible, width 8, s = x0-3 .. x0+10 (kind 1: s >= x0), 3 sub-cycle phases;  (2) collision D7 of CXM0FB, width 1 against full PF
  //  (3) HBLANK, lock only (kinds 0, 2): M held lit through HBLANK (RESM0 at line 1 c72/c73, ring parked), writes at c20..25 of line 3.  Not done for the release:
  //      the ring of a locked missile is not parked across the line end, so the case has no clean expectation in the spec
  task setup_g(input integer kind, input integer wid, input integer pf, input integer rcyc, input integer tcyc);
    reg m1; reg dr;   // m1: missile 1 (kinds 2, 3); dr: release (kinds 1, 3)
    begin
      m1 = (kind >= 2); dr = (kind % 2 == 1);
      clear_ops; mode = 0; junk_en = 0; setup_common;
      if (!m1) begin W(7, A_NUSIZ0, wid == 8 ? 8'h30 : 8'h00); W(8, A_ENAM0, 8'h02); end
      else begin W(4, A_COLUP1, 8'h0E); W(8, A_NUSIZ1, wid == 8 ? 8'h30 : 8'h00); W(11, A_ENAM1, 8'h02); end
      if (!dr) begin W(76 + 25, m1 ? A_RESP1 : A_RESP0, 8'h00); W(rcyc, m1 ? A_RESM1 : A_RESM0, 8'h00); end
      else begin W(9, m1 ? 6'h29 : 6'h28, 8'h02); W(rcyc, m1 ? A_RESP1 : A_RESP0, 8'h00); if (tcyc < 0) W(10, m1 ? A_GRP1 : A_GRP0, 8'hFF); end
      if (pf != 0) begin W(13, 6'h0D, 8'hF0); W(14, 6'h0E, 8'hFF); W(15, 6'h0F, 8'hFF); end
      if (tcyc >= 0) W(tcyc, m1 ? 6'h29 : 6'h28, dr ? 8'h00 : 8'h02);
    end
  endtask

  task t5g_run;
    begin
      integer kind, rc, cw, s, x0, xs, wn, p, lo, hi;
      reg want, enb, gm, fl;
      integer covg [0:3];
      nsc = 0; for (kind = 0; kind < 4; kind = kind + 1) covg[kind] = 0;
      for (kind = 0; kind < 4; kind = kind + 1)
        for (rc = 40; rc < 43; rc = rc + 1) begin
          setup_g(kind, 8, 0, rc - ((kind % 2 == 1) ? 2 : 0), -1); run_scene(4 * 456);
          x0 = -1; for (x = 159; x >= 0; x = x - 1) if (lit(3, x)) x0 = x;
          if (kind % 2 == 1 && x0 >= 0) x0 = x0 + 6;     // lock line, RESMP0 = 1 in n and n + 1 (n = xP + 2): L = n + 4 (spec 6.5), M0 draws from xP + 6
          ck(x0 >= 0, "T5G baseline: M0 (kind 1: P0) not found on line 3");
          if (x0 >= 0) for (cw = 0; cw < 76; cw = cw + 1) begin
            s = 3 * cw - 65;
            if (s >= x0 - 3 + kind % 2 && s <= x0 + 10) begin
              setup_g(kind, 8, 0, rc - ((kind % 2 == 1) ? 2 : 0), 228 + cw); run_scene(4 * 456);
              clear_sets; fl = (kind % 2 == 0);
              for (p = x0; p < x0 + 8; p = p + 1) st[p + 8] = fl ? (p <= s) : (p >= s + 1);
              check_row(3, -1, "T5G visible", kind * 100 + rc, cw);
              if (s >= x0 && s <= x0 + 7) covg[kind] = covg[kind] + 1;
              nsc = nsc + 1;
            end
          end
        end
      ck(covg[0] >= 3 && covg[1] >= 3 && covg[2] >= 3 && covg[3] >= 3, "T5G: write inside the lit span reached too few times");
      $display("T5G (1) visible pixel scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

      nsc = 0;
      for (kind = 0; kind < 4; kind = kind + 1)
        for (rc = 40; rc < 43; rc = rc + 1) begin
          setup_g(kind, 1, 0, rc - ((kind % 2 == 1) ? 2 : 0), -1); run_scene(4 * 456);
          x0 = -1; for (x = 159; x >= 0; x = x - 1) if (lit(3, x)) x0 = x;
          if (kind % 2 == 1 && x0 >= 0) x0 = x0 + 6;
          ck(x0 >= 0, "T5G baseline (width 1): M0 (kind 1: P0) not found on line 3");
          if (x0 >= 0) for (cw = 0; cw < 76; cw = cw + 1) begin
            s = 3 * cw - 65;
            if (s >= x0 - 3 + kind % 2 && s <= x0 + 3) begin
              setup_g(kind, 1, 1, rc - ((kind % 2 == 1) ? 2 : 0), 228 + cw);
              W(228 + 2, A_CXCLR, 8'h00); R(304 + 10, (kind >= 2) ? 6'h05 : 6'h04);
              run_scene(5 * 456);
              want = (kind % 2 == 0) ? (x0 <= s) : (x0 >= s + 1);
              ck(r_dout[6 * (304 + 10) + 5 + OFF][1] === want, "T5G collision D7 differs from the one-colour-clock-late rule");
              nsc = nsc + 1;
            end
          end
        end
      $display("T5G (2) collision scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

      nsc = 0;
      for (kind = 0; kind < 4; kind = kind + 2)
        for (rc = 72; rc < 74; rc = rc + 1) begin
          setup_g(kind, 8, 0, 76 + rc, -1); run_scene(4 * 456);
          xs = 160; for (x = 159; x >= 100; x = x - 1) if (lit(3, x)) xs = x;
          wn = 0; for (x = 0; x < 40; x = x + 1) if (lit(3, x) && wn == x) wn = wn + 1;
          ck(xs < 160 && wn >= 1, "T5G baseline HBLANK: M0 not parked lit at the line end");
          for (cw = 20; cw <= 25; cw = cw + 1) begin
            setup_g(kind, 8, 0, 76 + rc, 228 + cw); run_scene(4 * 456);
            clear_sets; fl = (kind % 2 == 0);
            for (p = 0; p < 160; p = p + 1) begin
              gm = (p >= xs) || (p < wn);
              enb = (68 + p - 1 >= 3 * cw + 3) ? !fl : fl;
              st[p + 8] = gm && enb;
            end
            check_row(3, -1, "T5G HBLANK", kind * 100 + rc, cw);
            nsc = nsc + 1;
          end
        end
      $display("T5G (3) HBLANK-held scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    end
  endtask

  // ------------------------------------------------------------------ T5H: NUSIZ copy enable when the step-out is advance 1 / advance 2 of a merged pair (spec 6.5 "Start" + "Object clock", chip-2600#457, #447)
  // Same rule as T5C, but the step-out advance falls in a visible-region HMOVE clock pair.  Spec: one extra pulse in colour clock n gives 2 advances in n and 0 in n + 1
  // (net zero), so the advances after the pulse sit where plain ticks would have put them, and the step-out of an object that sits at xs (the clock a plain tick
  // would have used) is advance 1 of the pair for a pulse in clock xs (kd = 1) and advance 2 of the pair for a pulse in clock xs - 1 (kd = 2).  Both advances are
  // held by the pulse's clock n, so the NUSIZ that decides the copy is the one held in colour clock n: a write whose window opens at pixel s <= n - 68 decides
  // (new value), a later one does not.  kd = 0 is no pulse (the T5C case: single advance).
  //  P0 (GRP0 = $80), two ways to place it (the RTL's ring phase differs with how the object was started, so both are covered):
  //   gm 0: no RES, main copy at pixel 3 after rst, moved right by sh = 0..14 with HMP0 = -min(sh, 8) and HMOVE at line 0 c = 10, the rest (sh - 8) with HMOVE at line 1 c = 2 (comb, HBLANK pulses only);
  //   gm 1: RESP0 on line 0, main at x0 = 3c - 60 (6.5 landing), moved right by sh = 0, 1, 2 with HMP0 and HMOVE at line 1 c = 2.
  //  sh picks the step-out clock n (= xs, or xs - 1 for kd = 2) = 2 mod 4, the only clocks a first pulse can have (6.6); gm 0 takes every sh in 0..14 with that, so the write
  //  (s = 3c - 65 = 1 mod 3) meets each copy at s - n in -1, 0, +1; gm 1 takes x0 (a multiple of 3, 6..39) to get n = 2 mod 4.  HMP0 = $90 (one pulse) and HMOVE at line 2 cycle cp whose first pulse
  //  (first_pulse, 6.6) is clock 68 + n.  Copy at count 3 / 7 / 15 = NUSIZ 001 / 010 / 100, so only the tested copy changes: main at x0 + sh and copy k at x0 + sh + 16, 32, 64 iff enabled.
  //  NUSIZ A is written on line 0 (c = 7), B on line 2 at cycle cw.  Checked on lines 2 (the write line) and 3 (B has held, the pulse has net zero motion).  Controls: no write (copy present).
  //  Expected values: spec rule only; the ref agrees (`tests/tia/ref_t5h.py` replays the same scenes through ref/tia.py; log `logs/tia-t5h-ref.log`).
  task t5h_run;
    begin
      integer kd, kc, gm, sh, dr, x0, cres, xs, nn2, cpp, cwn, sw, ofc, sh1, sh2, ex, eA, eB, ci, k5, cov [0:2][0:2][0:2];
      reg [2:0] va, vb, en;
      nsc = 0;
      for (kd = 0; kd < 3; kd = kd + 1) for (kc = 0; kc < 3; kc = kc + 1) for (ci = 0; ci < 3; ci = ci + 1) cov[kd][kc][ci] = 0;
      for (kd = 0; kd < 3; kd = kd + 1) for (kc = 0; kc < 3; kc = kc + 1) for (gm = 0; gm < 2; gm = gm + 1) for (sh = 0; sh < 15; sh = sh + 1) begin
        ofc = (kc == 0) ? 10 : (kc == 1) ? 26 : 58; en = (kc == 0) ? 3'b001 : (kc == 1) ? 3'b010 : 3'b100;
        x0 = -1;
        if (gm == 0) begin
          if (kd == 0 ? (sh <= 2) : (((3 + ofc + sh - (kd == 2 ? 1 : 0)) % 4) == 2)) x0 = 3;
        end else if (sh <= 2) begin
          for (k5 = 6; k5 <= 39 && x0 < 0; k5 = k5 + 3) begin
            if (kd == 0) begin if (k5 == 12) x0 = k5; end
            else if (((k5 + ofc + sh - (kd == 2 ? 1 : 0)) % 4) == 2) x0 = k5;
          end
          ck(x0 >= 0, "T5H: no x0 for this (kd, kc, sh)");
        end
        if (x0 >= 0) begin
          xs = x0 + ofc + sh;              // pixel of the step-out clock a plain tick would use
          nn2 = xs - (kd == 2 ? 1 : 0);     // the clock that holds the step-out advance (and the pulse)
          cres = (x0 + 60) / 3; cpp = -1;
          for (cwn = 20; cwn <= 53; cwn = cwn + 1) if (first_pulse(cwn) == 68 + nn2) cpp = cwn;
          if (kd != 0) ck(cpp >= 0, "T5H: no HMOVE cycle with its first pulse in the step-out clock");
          sh1 = (sh > 8) ? 8 : sh; sh2 = sh - sh1;
          if (kd == 0 || cpp >= 0) for (dr = 0; dr < 3; dr = dr + 1) begin     // dr 0: enable (A = 000, B = copy), 1: cancel (A = copy, B = 000), 2: control (no write, A = copy)
            va = (dr == 0) ? 3'b000 : en; vb = (dr == 0) ? en : 3'b000;
            eA = (dr == 0) ? 0 : 1; eB = (dr == 0) ? 1 : 0;
            for (cwn = 20; cwn <= 61; cwn = cwn + 1) if (dr != 2 || cwn == 20) begin
              sw = 3 * cwn - 65;
              if (dr == 2 || (sw >= nn2 - 4 && sw <= nn2 + 4)) begin
                clear_ops; mode = 0; junk_en = 0; setup_common;
                W(7, A_NUSIZ0, {5'b0, va}); W(8, A_GRP0, 8'h80);
                if (gm == 1) begin
                  W(cres, A_RESP0, 8'h00);
                  if (sh != 0) begin W(70, A_HMP0, {(4'd0 - sh[3:0]), 4'b0}); W(76 + 2, A_HMOVE, 8'h00); end
                end else begin
                  if (sh1 != 0) begin W(9, A_HMP0, {(4'd0 - sh1[3:0]), 4'b0}); W(10, A_HMOVE, 8'h00); end
                  if (sh2 != 0) begin W(70, A_HMP0, {(4'd0 - sh2[3:0]), 4'b0}); W(76 + 2, A_HMOVE, 8'h00); end
                end
                if (kd != 0) begin W(76 + 20, A_HMP0, 8'h90); W(152 + cpp, A_HMOVE, 8'h00); end
                if (dr != 2) W(152 + cwn, A_NUSIZ0, {5'b0, vb});
                run_scene(5 * 456);
                for (k5 = 2; k5 <= 3; k5 = k5 + 1) begin
                  clear_sets; st[x0 + sh + 8] = 1;
                  ex = (dr == 2) ? eA : (k5 == 3) ? eB : ((sw <= nn2) ? eB : eA);
                  if (ex != 0) st[x0 + sh + ((kc == 0) ? 16 : (kc == 1) ? 32 : 64) + 8] = 1;
                  check_row(k5, -1, "T5H copy enable", kd * 10000 + kc * 1000 + gm * 100 + sh * 10 + dr, cwn);
                end
                if (dr != 2) begin
                  ci = sw - nn2 + 1; if (ci >= 0 && ci <= 2) cov[kd][kc][ci] = cov[kd][kc][ci] + 1;
                end
                nsc = nsc + 1;
              end
            end
          end
        end
      end
      for (kd = 0; kd < 3; kd = kd + 1) for (kc = 0; kc < 3; kc = kc + 1) for (ci = 0; ci < 3; ci = ci + 1) ck(cov[kd][kc][ci] > 0, "T5H: write window (before/at/after the step-out clock) never reached for a (kd, kc)");
      $display("T5H merged-advance copy-enable scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    end
  endtask

  initial begin
    $dumpfile("build/tb_top.vcd");
    calibrate;
    if ($test$plusargs("t5g_only")) begin t5g_run; $display("checks: %0d  failures: %0d", nchk, fails); if (fails == 0) $display("PASS"); else $display("FAIL: %0d of %0d checks", fails, nchk); $finish; end
    if ($test$plusargs("t5h_only")) begin t5h_run; $display("checks: %0d  failures: %0d", nchk, fails); if (fails == 0) $display("PASS"); else $display("FAIL: %0d of %0d checks", fails, nchk); $finish; end
    if ($test$plusargs("t5e_only")) begin t5e_run; $display("checks: %0d  failures: %0d", nchk, fails); if (fails == 0) $display("PASS"); else $display("FAIL: %0d of %0d checks", fails, nchk); $finish; end

    // ------------------------------------------------------------------ CS: all 16 cs values
    for (cv = 0; cv < 16; cv = cv + 1) begin
      clear_ops; mode = 0; junk_en = 1;
      W(30, A_COLUBK, 8'h2A);                       // col 2, lum 5
      for (j = 0; j < 1; j = j + 1) begin op_k[40] = 2; op_cs[40] = cv[3:0]; op_a[40] = 6'h00; end   // CXM0P read
      op_cs[30] = cv[3:0];
      run_scene(912);
      // COLUBK write took effect iff selected
      okv = 1;
      for (t0 = 6 * 30 + 6 + 4; t0 < 450; t0 = t0 + 2)
        if (r_blk[t0 + OFF] === 1'b0)
          if (!(cv[3:0] == SEL ? (r_lum[t0 + OFF] == 3'd5 && r_col[t0 + OFF] == 4'd2) : (r_lum[t0 + OFF] == 3'd0 && r_col[t0 + OFF] == 4'd0))) okv = 0;
      ck(okv, "CS: COLUBK write effect does not match cs == 0010");
      // d_oe: zero everywhere except the read's three phi2 = 1 ticks, where 11 iff selected
      okv = 1;
      for (t0 = 0; t0 < 912; t0 = t0 + 1)
        if (t0 >= 6 * 40 + 3 && t0 <= 6 * 40 + 5) begin if (r_doe[t0 + OFF] !== (cv[3:0] == SEL ? 2'b11 : 2'b00)) okv = 0; end
        else if (r_doe[t0 + OFF] !== 2'b00) okv = 0;
      ck(okv, "CS: d_oe not (select & read & phi2) for this cs");
      // C1: phi0 = (t mod 6) >= 3
      okv = 1;
      for (t0 = 0; t0 < 912; t0 = t0 + 1) if (r_phi0[t0 + OFF] !== ((t0 % 6) >= 3)) okv = 0;
      ck(okv, "C1: phi0 != (t mod 6) >= 3");
    end
    $display("CS done: fails=%0d checks=%0d", fails, nchk);

    // ------------------------------------------------------------------ C2 junk, C4 write timing: COLUBK at every c = 22..74
    for (cc = 22; cc <= 74; cc = cc + 1) begin
      clear_ops; mode = 0; junk_en = 1;
      W(cc, A_COLUBK, 8'h2A);
      run_scene(480);
      ck(r_lum[6 * cc + 5 + OFF] == 3'd0 && r_col[6 * cc + 5 + OFF] == 4'd0 && r_lum[6 * cc + 4 + OFF] == 3'd0, "C4: COLUBK changed before tick 6c+6");
      ck(r_lum[6 * cc + 6 + OFF] == 3'd5 && r_col[6 * cc + 6 + OFF] == 4'd2, "C4: COLUBK not new from tick 6c+6");
      ck(r_lum[6 * cc + 7 + OFF] == 3'd5 && r_col[6 * cc + 7 + OFF] == 4'd2, "C4: COLUBK not held in tick 6c+7");
      okv = 1;
      for (t0 = 6 * cc + 6; t0 < 455; t0 = t0 + 1) if (r_lum[t0 + OFF] != 3'd5 || r_col[t0 + OFF] != 4'd2) okv = 0;
      ck(okv, "C2: COLUBK lost or changed by bus junk during phi2 = 0");
      okv = 1;
      for (t0 = 136; t0 < 6 * cc + 6; t0 = t0 + 1) if (r_lum[t0 + OFF] != 3'd0 || r_col[t0 + OFF] != 4'd0) okv = 0;
      ck(okv, "C2: COLUBK changed by bus junk before the write");
    end
    $display("C2/C4 done: fails=%0d checks=%0d", fails, nchk);

    // ------------------------------------------------------------------ C3 strobes as 3-tick levels, observed through the top
    // WSYNC (6.3): c = 0 parks a full line, c = 75 (window inside SHB) is ignored, c = 1 and 74 set and release at the next SHB
    for (j = 0; j < 4; j = j + 1) begin
      cc = (j == 0) ? 0 : (j == 1) ? 1 : (j == 2) ? 74 : 75;
      clear_ops; mode = 0; junk_en = 0;
      W(cc, A_WSYNC, 8'h00);
      run_scene(960);
      if (cc == 75) begin
        okv = 1; for (t0 = 0; t0 < 900; t0 = t0 + 1) if (r_rdy[t0 + OFF] !== 1'b1) okv = 0;
        ck(okv, "C3: WSYNC at c = 75 must be ignored (rdy stays 1)");
      end else begin
        okv = 1; for (t0 = 0; t0 < 6 * cc + 6; t0 = t0 + 1) if (r_rdy[t0 + OFF] !== 1'b1) okv = 0;
        ck(okv, "C3: rdy low before the WSYNC window");
        okv = 1; for (t0 = 6 * cc + 10; t0 < 456; t0 = t0 + 1) if (r_rdy[t0 + OFF] !== 1'b0) okv = 0;
        ck(okv, "C3: rdy not low from the WSYNC window to SHB");
        okv = 1; for (t0 = 460; t0 < 900; t0 = t0 + 1) if (r_rdy[t0 + OFF] !== 1'b1) okv = 0;
        ck(okv, "C3: rdy not released after the next SHB");
      end
    end
    // RSYNC c = 40: the counter resets, HBLANK on at CLK 3c+6 = tick 6c+12; the next blank end 136 ticks later
    clear_ops; mode = 0; junk_en = 0;
    W(40, A_RSYNC, 8'h00);
    run_scene(780);
    ck(r_blk[6 * 40 + 11 - 2 + OFF] === 1'b0 && r_blk[6 * 40 + 11 + OFF] === 1'b0, "C3: RSYNC c=40: blk on before tick 6c+12");
    ck(r_blk[6 * 40 + 12 + OFF] === 1'b1 && r_blk[6 * 40 + 13 + OFF] === 1'b1, "C3: RSYNC c=40: blk not on at tick 6c+12");
    ck(r_blk[6 * 40 + 12 + 134 + OFF] === 1'b1 && r_blk[6 * 40 + 12 + 136 + OFF] === 1'b0, "C3: RSYNC c=40: blk not off 136 ticks after the new origin");
    okv = 1; for (t0 = 6 * 40 + 12 + 136; t0 < 6 * 40 + 12 + 456 - 1; t0 = t0 + 1) if (r_blk[t0 + OFF] !== 1'b0) okv = 0;
    ck(okv, "C3: RSYNC c=40: new line is not 456 ticks long");
    ck(r_blk[6 * 40 + 12 + 456 + OFF] === 1'b1, "C3: RSYNC c=40: no blank at the new line's second origin");
    // HMOVE strobe at c: comb (blank ends at CLK 76 = tick 152) on line 0 for c <= 19, on line 1 for c = 74, 75, nowhere for 20..73
    for (j = 0; j < 12; j = j + 1) begin
      case (j) 0: cc = 0; 1: cc = 1; 2: cc = 3; 3: cc = 19; 4: cc = 20; 5: cc = 21; 6: cc = 30; 7: cc = 50; 8: cc = 73; 9: cc = 74; 10: cc = 75; default: cc = 2; endcase
      clear_ops; mode = 0; junk_en = 0;
      W(cc, A_HMOVE, 8'h00);
      run_scene(1380);
      for (ln = 0; ln < 3; ln = ln + 1) begin
        fall = -1;
        for (t0 = 456 * ln + 100; t0 < 456 * ln + 200 && fall < 0; t0 = t0 + 1) if (r_blk[t0 + OFF] === 1'b0 && r_blk[t0 - 1 + OFF] === 1'b1) fall = t0 - 456 * ln;
        expfall = 136;
        if (ln == 0 && cc <= 19) expfall = 152;
        if (ln == 1 && (cc == 74 || cc == 75)) expfall = 152;
        ck(fall == expfall, "C3: HMOVE comb: blank end tick wrong (expected 152 only where spec 6.6 says comb)");
        if (fall != expfall) $display("   HMOVE c=%0d line %0d: blk fell at tick %0d expected %0d", cc, ln, fall, expfall);
      end
    end
    // CXCLR level: P0 and P1 overlap in line 1 (CXPPMM D7), read at c = 60 (set), CXCLR at c = 61, read at c = 62 (clear)
    for (j = 0; j < 3; j = j + 1) begin
      cc = (j == 0) ? 61 : (j == 1) ? 62 : 70;       // CXCLR write cycle in line 1; read cycles follow
      clear_ops; mode = 0; junk_en = 0;
      setup_common;
      W(8, A_GRP0, 8'hFF); W(9, A_GRP1, 8'hFF); W(40, A_RESP0, 8'h00); W(41, A_RESP1, 8'h00);
      R(76 + 58, 6'h07); W(76 + cc, A_CXCLR, 8'h00); R(76 + cc + 1, 6'h07); R(76 + cc + 2, 6'h07);
      run_scene(1000);
      ck(r_dout[6 * (76 + 58) + 5 + OFF][1] === 1'b1 && r_doe[6 * (76 + 58) + 5 + OFF][1] === 1'b1, "C3: CXPPMM D7 not set before CXCLR");
      ck(r_dout[6 * (76 + cc + 1) + 5 + OFF][1] === 1'b0, "C3: CXPPMM D7 not clear the cycle after CXCLR");
      ck(r_dout[6 * (76 + cc + 2) + 5 + OFF][1] === 1'b0, "C3: CXPPMM D7 not clear two cycles after CXCLR");
    end
    $display("C3 done: fails=%0d checks=%0d", fails, nchk);

    // ------------------------------------------------------------------ DOE: d_oe = phi2 & R/W & select & read-map mask, random bus
    for (j = 0; j < 4; j = j + 1) begin
      clear_ops; mode = 1; junk_en = 0; seed = 100 + j;
      run_scene(1800);
      mode = 0;
      okv = 1; nbad = 0;
      for (t0 = 0; t0 < 1800; t0 = t0 + 1) begin
        // expected per spec 6.1 read map, address = a[3:0]; CXBLPF (6) D6 is [check]: only D7 asserted
        cur = 8'h00;
        if (i_phi2[t0 + OFF] && i_rw[t0 + OFF] && i_cs[t0 + OFF] == SEL) begin
          if (i_a[t0 + OFF][3:0] <= 4'h7) cur[1:0] = 2'b11;
          else if (i_a[t0 + OFF][3:0] <= 4'hD) cur[1:0] = 2'b10;
        end
        if (i_a[t0 + OFF][3:0] == 4'h6 && i_phi2[t0 + OFF] && i_rw[t0 + OFF] && i_cs[t0 + OFF] == SEL) begin
          if (r_doe[t0 + OFF][1] !== 1'b1) begin okv = 0; nbad = nbad + 1; end
        end else if (r_doe[t0 + OFF] !== cur[1:0]) begin
          okv = 0; nbad = nbad + 1;
          if (nbad <= 3) $display("   DOE tick %0d phi2=%b rw=%b cs=%b a=%h d_oe=%b expected %b", t0, i_phi2[t0 + OFF], i_rw[t0 + OFF], i_cs[t0 + OFF], i_a[t0 + OFF], r_doe[t0 + OFF], cur[1:0]);
        end
      end
      ck(okv, "DOE: d_oe differs from phi2 & R/W & select & read map");
    end
    $display("DOE done: fails=%0d checks=%0d", fails, nchk);

    if ($test$plusargs("quick")) begin   // CS, C2, C4, C3, DOE only (mutant self-check)
      $display("checks: %0d  failures: %0d", nchk, fails);
      if (fails == 0) $display("PASS"); else $display("FAIL: %0d of %0d checks", fails, nchk);
      $finish;
    end

    // ------------------------------------------------------------------ C6 pixel outputs constant over both ticks of a colour clock
    for (j = 0; j < 4; j = j + 1) begin
      clear_ops; mode = 0; junk_en = 0; seed = 7 + j;
      for (cc = 0; cc < 76 * 5; cc = cc + 1) begin
        rnd = $random(seed);
        if (rnd[2:0] != 0 || cc < 12) begin
          // random write to any TIA register except RSYNC and WSYNC
          rnd = $random(seed); n = rnd[15:8] % 45; if (n == 3 || n == 2) n = 9;
          rnd = $random(seed);
          if (cc < 12 && (cc % 4) == 0) begin n = 6'h08; rnd = 8'hFE; end          // COLUPF bright
          if (cc < 12 && (cc % 4) == 1) begin n = 6'h0E; rnd = 8'hA5; end          // PF1 pattern
          if (cc < 12 && (cc % 4) == 2) begin n = 6'h1B; rnd = 8'hFF; end          // GRP0
          if (cc < 12 && (cc % 4) == 3) begin n = 6'h1D; rnd = 8'h02; end          // ENAM0
          if (n == 6'h01) rnd = 8'h00;                                              // keep VBLANK off (video visible)
          W(cc, n[5:0], rnd[7:0]);
        end
      end
      run_scene(5 * 456);
      okv = 1; nbad = 0;
      for (n = 0; n < 5 * 228; n = n + 1) begin
        if (r_syn[2 * n + OFF] !== r_syn[2 * n + 1 + OFF] || r_blk[2 * n + OFF] !== r_blk[2 * n + 1 + OFF] ||
            r_lum[2 * n + OFF] !== r_lum[2 * n + 1 + OFF] || r_col[2 * n + OFF] !== r_col[2 * n + 1 + OFF]) begin
          okv = 0; nbad = nbad + 1;
          if (nbad <= 3) $display("   C6 colour clock %0d: syn %b/%b blk %b/%b lum %0d/%0d col %0d/%0d", n, r_syn[2*n+OFF], r_syn[2*n+1+OFF], r_blk[2*n+OFF], r_blk[2*n+1+OFF], r_lum[2*n+OFF], r_lum[2*n+1+OFF], r_col[2*n+OFF], r_col[2*n+1+OFF]);
        end
      end
      ck(okv, "C6: a pixel output changed between the two ticks of a colour clock");
    end
    $display("C6 done: fails=%0d checks=%0d", fails, nchk);

    // ------------------------------------------------------------------ PER: object counter period = 160 advances
    // RESxx at cycle c in line 0: missile at 3c-61 and ball at 3c-61 (s+4), player at 3c-60 (s+5), on lines 1..4 (ball on 0..4)
    for (j = 0; j < 7; j = j + 1) begin
      case (j) 0: cc = 22; 1: cc = 30; 2: cc = 40; 3: cc = 50; 4: cc = 60; 5: cc = 66; default: cc = 71; endcase
      // missile and ball together, then player alone (separate scenes: the player is 8 px wide and would overlap)
      clear_ops; mode = 0; junk_en = 0; setup_common;
      W(8, A_ENAM0, 8'h02); W(9, A_ENABL, 8'h02); W(cc, A_RESM0, 8'h00); W(cc + 1, A_RESBL, 8'h00);
      run_scene(5 * 456);
      for (ln = 0; ln < 5; ln = ln + 1) begin
        clear_sets;
        // M0: on line 0 the start due at pixel 2 after rst (spec 5) is still in flight only if s < 2 (s = 3cc-65, so cc = 22);
        // RESM0 then re-phases it to s+4 (spec 6.5 per #242). For later cc it was drawn at 2 before the RES and no start follows.
        if (ln >= 1 || 3 * cc - 65 < 2) st[3 * cc - 61 + 8] = 1;
        st[3 * (cc + 1) - 61 + 8] = 1;                         // BL, RESBL one cycle later (same line from s+4)
        // line 0: the start due at pixel 2 after rst may still light before RESM0 takes effect; compare only from the
        // missile's RES landing point on (it is re-phased to s+4 there).
        skip_lt = (ln == 0) ? 3 * cc - 61 : 0;
        // pixels: M0 at s+4, BL at s'+4; both lit in lum 7 (COLUP0 = COLUPF = 0E)
        check_row(ln, -1, "PER missile+ball", cc, ln);
        skip_lt = 0;
      end
      clear_ops; mode = 0; junk_en = 0; setup_common;
      W(8, A_GRP0, 8'hFF); W(cc, A_RESP0, 8'h00);
      if (cc <= 66) begin
        run_scene(5 * 456);
        for (ln = 1; ln < 5; ln = ln + 1) begin
          clear_sets; for (k2 = 0; k2 < 8; k2 = k2 + 1) st[3 * cc - 60 + k2 + 8] = 1;
          check_row(ln, -1, "PER player", cc, ln);
        end
      end
    end
    $display("PER done: fails=%0d checks=%0d", fails, nchk);

    // ------------------------------------------------------------------ T6M: visible-region pulses on a 1-px missile
    // HM = 9 gives one pulse, HM = 7 fifteen (HM ^ 8, spec 6.6).  c' = HMOVE cycle in line 1 (spec c 20..53: zero net motion).
    nsc = 0;
    for (cmv = 20; cmv <= 53; cmv = cmv + 1) begin
      xe0 = first_pulse(cmv) - 68;
      for (Xm = xe0 - 3; Xm <= xe0 + 3; Xm = Xm + 1) if (Xm >= 5 && Xm <= 150 && ((Xm + 61) % 3) == 0) begin
        cres = (Xm + 61) / 3;
        clear_ops; mode = 0; junk_en = 0; setup_common;
        W(8, A_ENAM0, 8'h02); W(9, A_HMM0, 8'h90); W(cres, A_RESM0, 8'h00); W(76 + cmv, A_HMOVE, 8'h00);
        run_scene(3 * 456);
        clear_sets; st[Xm + 8] = 1; pl[xe0 + 8] = 1;
        check_row(1, -1, "T6M 1 pulse line 1", cmv, Xm);
        clear_sets; st[Xm + 8] = 1;
        check_row(2, -1, "T6M 1 pulse line 2 (net zero)", cmv, Xm);
        nsc = nsc + 1;
      end
    end
    $display("T6M single-pulse scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    nsc = 0;
    for (cmv = 20; cmv <= 40; cmv = cmv + 3) begin
      xe0 = first_pulse(cmv) - 68;
      for (Xm = xe0 - 3; Xm <= xe0 + 63; Xm = Xm + 1) if (Xm >= 5 && Xm <= 150 && ((Xm + 61) % 3) == 0) begin
        cres = (Xm + 61) / 3;
        clear_ops; mode = 0; junk_en = 0; setup_common;
        W(8, A_ENAM0, 8'h02); W(9, A_HMM0, 8'h70); W(cres, A_RESM0, 8'h00); W(76 + cmv, A_HMOVE, 8'h00);
        run_scene(3 * 456);
        clear_sets; st[Xm + 8] = 1; for (k2 = 0; k2 < 15; k2 = k2 + 1) pl[xe0 + 4 * k2 + 8] = 1;
        check_row(1, -1, "T6M 15 pulses line 1", cmv, Xm);
        clear_sets; st[Xm + 8] = 1;
        check_row(2, -1, "T6M 15 pulses line 2 (net zero)", cmv, Xm);
        nsc = nsc + 1;
      end
    end
    $display("T6M 15-pulse scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

    // ------------------------------------------------------------------ T6P: one pulse on a player; first bit never skipped
    nsc = 0;
    for (pat = 0; pat < 2; pat = pat + 1) begin
      cur = (pat == 0) ? 8'hB5 : 8'h81;
      for (cmv = 20; cmv <= 53; cmv = cmv + 1) begin
        xe0 = first_pulse(cmv) - 68;
        for (x0 = xe0 - 9; x0 <= xe0 + 1; x0 = x0 + 1) if (x0 >= 6 && x0 <= 140 && ((x0 + 60) % 3) == 0) begin
          cres = (x0 + 60) / 3;
          clear_ops; mode = 0; junk_en = 0; setup_common;
          W(8, A_GRP0, cur); W(9, A_HMP0, 8'h90); W(cres, A_RESP0, 8'h00); W(76 + cmv, A_HMOVE, 8'h00);
          run_scene(3 * 456);
          clear_sets; for (k2 = 0; k2 < 8; k2 = k2 + 1) st[x0 + k2 + 8] = cur[7 - k2];
          // spec 6.5 Players (#262/#267), 1x.  p = scan bit index before the clock's advances = x_e - x0 - 1 (bit drawn at pixel x_e - 1).
          // Second advance taken: at the start decode (x_e = x0 - 1: first bit a clock early and wider), at p = 0 (bit 0 already drawn, x_e = x0 + 1,
          // merge-delivery leg 2) and at p = 3 (x_e = x0 + 4).  Refused at p = 1, 2, 4..7 (taken in n + 1: plain ticks, draws as with no pulse);
          // x_e = x0 (the start clock itself) is not asserted below; x_e >= x0 + 9 is past the scan.
          if (xe0 == x0 - 1 || xe0 == x0 + 1 || xe0 == x0 + 4) pl[xe0 + 8] = 1;
          // x_e == x0 (pulse on the first pixel) is not asserted: spec 6.5 "0 in n+1" vs "consumed" is open, chip-2600#136
          if (xe0 != x0) check_row(1, -1, "T6P player line 1", cmv, x0);
          clear_sets; for (k2 = 0; k2 < 8; k2 = k2 + 1) st[x0 + k2 + 8] = cur[7 - k2];
          check_row(2, -1, "T6P player line 2 (net zero)", cmv, x0);
          nsc = nsc + 1;
        end
      end
    end
    $display("T6P scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

    // ------------------------------------------------------------------ T6R: RESM0 on an advance (spec 6.5 "RES vs an advance")
    // HM = 7 at c' = 20 puts 15 pulses on CLK 74, 78, ..., 130; RESM0 at cycle c in line 0 with the pulse in its window (c = 1 mod 4: 3c+3 = 2 mod 4)
    // or beside it.  c = 2 mod 4 is the spec's [check] case and is not asserted.  The reset wins: M0 lands at 3c - 61 on lines 1 and 2.
    nsc = 0;
    for (cres = 22; cres <= 62; cres = cres + 1) if ((cres % 4) != 2) begin
      Xm = 3 * cres - 61;
      clear_ops; mode = 0; junk_en = 0; setup_common;
      W(8, A_ENAM0, 8'h02); W(9, A_HMM0, 8'h70); W(20, A_HMOVE, 8'h00); W(cres, A_RESM0, 8'h00);
      run_scene(3 * 456);
      for (ln = 1; ln <= 2; ln = ln + 1) begin
        clear_sets; st[Xm + 8] = 1;
        check_row(ln, -1, "T6R RESM0 on an advance", cres, ln);
      end
      nsc = nsc + 1;
    end
    $display("T6R scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);

    // ------------------------------------------------------------------ T5R: RES over a start in flight (spec 6.5, chip-2600#266, #280)
    // Expected columns come from the spec rules by hand (s = 3c - 65, pixel x = colour clock 68 + x).  Case 4 (a merge delivering clock L's advance
    // in L - 1) is not hand-derivable at pixel level: its arbiter is MVT collision/merge-delivery-replant leg 7 (tests/mvt, logs/mvt-rtl.log).
    nsc = 0;
    // (1) RES in HBLANK with nothing in flight: an earlier visible RES at c0 (s0 = 3 c0 - 65 >= 25) leaves the main copy due at s0 + 5 (P) / s0 + 4 (M)
    //     on line 1.  A RESPx/RESMx in HBLANK of line 1 (cycle ch) resets the counter first: no main copy on line 1, NUSIZ copy at 19 (P) / 18 (M)
    //     (blank arm columns), then the blank arm's main copy 3 (P) / 2 (M) plus the copy on lines 2 and 3.
    for (j = 0; j < 2; j = j + 1)
      for (cc = 0; cc < 4; cc = cc + 1)
        for (cv = 0; cv < 4; cv = cv + 1) begin
          case (cc) 0: cres = 30; 1: cres = 40; 2: cres = 55; default: cres = 70; endcase
          case (cv) 0: cmv = 10; 1: cmv = 14; 2: cmv = 18; default: cmv = 21; endcase
          clear_ops; mode = 0; junk_en = 0; setup_common; W(7, A_NUSIZ0, 8'h01);
          if (j == 0) begin W(8, A_GRP0, 8'hFF); W(cres, A_RESP0, 8'h00); W(76 + cmv, A_RESP0, 8'h00); end
          else        begin W(8, A_ENAM0, 8'h02); W(cres, A_RESM0, 8'h00); W(76 + cmv, A_RESM0, 8'h00); end
          run_scene(4 * 456);
          for (ln = 1; ln <= 3; ln = ln + 1) begin
            clear_sets;
            if (j == 0) begin
              if (ln >= 2) for (k2 = 0; k2 < 8; k2 = k2 + 1) st[3 + k2 + 8] = 1;
              for (k2 = 0; k2 < 8; k2 = k2 + 1) st[19 + k2 + 8] = 1;
            end else begin
              if (ln >= 2) st[2 + 8] = 1;
              st[18 + 8] = 1;
            end
            check_row(ln, -1, (j == 0) ? "T5R P HBL none" : "T5R M HBL none", cres, cmv * 10 + ln);
          end
          nsc = nsc + 1;
        end
    $display("T5R (1) HBLANK RES with nothing in flight: scenes %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    // (2) RES in HBLANK over the post-rst start (blank arm, in flight across HBLANK): it still draws at 3 (P) / 2 (M) on its own line, and on every
    //     later line (an earlier HBLANK RES on line 0 leaves the blank arm start in flight across line 1's HBLANK).  NUSIZ0 = %001: copy at 19 / 18.
    nsc = 0;
    for (j = 0; j < 2; j = j + 1)
      for (cc = 10; cc <= 21; cc = cc + 1)
        for (cv = 0; cv < 4; cv = cv + 1) begin
          case (cv) 0: cmv = 0; 1: cmv = 10; 2: cmv = 15; default: cmv = 21; endcase     // second HBLANK RES on line 1 (0 = none)
          clear_ops; mode = 0; junk_en = 0; setup_common; W(7, A_NUSIZ0, 8'h01);
          if (j == 0) begin W(8, A_GRP0, 8'hFF); W(cc, A_RESP0, 8'h00); if (cmv != 0) W(76 + cmv, A_RESP0, 8'h00); end
          else        begin W(8, A_ENAM0, 8'h02); W(cc, A_RESM0, 8'h00); if (cmv != 0) W(76 + cmv, A_RESM0, 8'h00); end
          run_scene(4 * 456);
          for (ln = 0; ln <= 2; ln = ln + 1) begin
            clear_sets;
            if (j == 0) begin for (k2 = 0; k2 < 8; k2 = k2 + 1) begin st[3 + k2 + 8] = 1; st[19 + k2 + 8] = 1; end end
            else begin st[2 + 8] = 1; st[18 + 8] = 1; end
            check_row(ln, -1, (j == 0) ? "T5R P HBL blank-arm" : "T5R M HBL blank-arm", cc, cmv * 10 + ln);
          end
          nsc = nsc + 1;
        end
    $display("T5R (2) HBLANK RES over a start in flight: scenes %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    // (3) Player start due at s + 1 is unchanged: NUSIZ0 = %011 (copies at 3, 19, 35), RESP0 at c = 33 (s = 34): the copy due at 35 = s + 1 draws at 35 (GRP0 = $80: only the first pixel, the spec asserts nothing after s + 1);
    //     after the reset the counter's copies draw at s + 21 = 55 and s + 37 = 71 (and on line 1 the main copy at s + 5 = 39 with them).
    //     A player start due at 3 = s + 2 (c = 22, s = 1) is not that case: it moves to L = s + 5 = 6.  (M/BL due at s + 1 -> s + 4: PER cc = 22.)
    nsc = 0;
    clear_ops; mode = 0; junk_en = 0; setup_common; W(7, A_NUSIZ0, 8'h03); W(8, A_GRP0, 8'h80); W(33, A_RESP0, 8'h00);
    run_scene(4 * 456);
    clear_sets;
    for (k2 = 0; k2 < 1; k2 = k2 + 1) begin st[3 + k2 + 8] = 1; st[19 + k2 + 8] = 1; st[35 + k2 + 8] = 1; st[55 + k2 + 8] = 1; st[71 + k2 + 8] = 1; end
    check_row(0, -1, "T5R P s+1 kept", 33, 0);
    clear_sets;
    for (k2 = 0; k2 < 1; k2 = k2 + 1) begin st[39 + k2 + 8] = 1; st[55 + k2 + 8] = 1; st[71 + k2 + 8] = 1; end
    check_row(1, -1, "T5R P s+1 kept ln1", 33, 1);
    nsc = nsc + 2;
    clear_ops; mode = 0; junk_en = 0; setup_common; W(8, A_GRP0, 8'hFF); W(22, A_RESP0, 8'h00);
    run_scene(4 * 456);
    for (ln = 0; ln <= 2; ln = ln + 1) begin
      clear_sets; for (k2 = 0; k2 < 8; k2 = k2 + 1) st[6 + k2 + 8] = 1;
      check_row(ln, -1, "T5R P s+2 to s+5", 22, ln);
      nsc = nsc + 1;
    end
    $display("T5R (3) player start due at s + 1 / s + 2: checks %0d  fails=%0d checks=%0d", nsc, fails, nchk);

    // ------------------------------------------------------------------ T5L: RESMP write window around the bit-2 entry (spec 6.5 "RESMP is a level gate", chip-2600#343, #355)
    // Player: GRP0 = $80 (first pixel only lit), RESP0 at line 0 c = 40, HMP0 = hm and HMOVE at line 1 c = 3 (moves the player by 0..2 so every phase of
    // a 3-colour-clock write lands on every offset d).  x0 = first lit pixel of the player on line 3, measured in a baseline scene with no RESMP and no
    // ENAM0 (the player position is not under test).  Contract landing (spec 6.5 Release position) = x0 + {4, 6, 10} for NUSIZ0 = 000, 101, 111, so the
    // bit-2 entry clock is n = landing - 2 (pixels; colour clock 68 + n).  An RESMP0 write in cycle c holds from pixel 3c - 65 (4.3 C4); d = (3c - 65) - n.
    // Gate per spec: reset asserted in clock k iff RESMP = 1 in k, for k = n and n + 1; landing set by the last asserted clock.
    //  Lock (0 -> 1 on line 2, release in HBLANK of line 3, which moves nothing): d <= 1 -> contract (RESMP = 1 in n + 1), d >= 2 -> no lock.
    //  Release (RESMP = 1 from line 1 HBLANK, so line 1 locked at contract; 1 -> 0 on line 2): d <= 0 -> 0 in n and n + 1: no lock, missile stays at the
    //  line-1 contract position; d = 1 -> reset in n only: contract - 1 [check, spec]; d >= 2 -> contract.
    // Missile (ENAM0 = 2, width 1, free-running post-rst column 2 until a lock) read on line 3, after the release; line 3 expected = player + missile.
    begin : t5l
      integer nz, hm, cp, ncode, wdt, off, xp, npix, dd, cw, mpos, pk, kind, k3, hits [0:2][0:2][0:7];
      reg [7:0] nzv;
      reg bl;
      reg [8*20-1:0] tg;
      nsc = 0;
      for (nz = 0; nz < 3; nz = nz + 1) for (hm = 0; hm < 3; hm = hm + 1) for (dd = 0; dd < 8; dd = dd + 1) hits[nz][hm][dd] = 0;
      for (nz = 0; nz < 3; nz = nz + 1) begin
        case (nz) 0: begin nzv = 8'h00; wdt = 1; off = 4; end 1: begin nzv = 8'h05; wdt = 2; off = 6; end default: begin nzv = 8'h07; wdt = 4; off = 10; end endcase
        for (hm = 0; hm < 3; hm = hm + 1) begin
          // baseline: player alone
          clear_ops; mode = 0; junk_en = 0; setup_common; W(7, A_NUSIZ0, nzv); W(8, A_GRP0, 8'h80); W(9, A_HMP0, {hm[3:0], 4'h0});
          W(40, A_RESP0, 8'h00); W(76 + 3, A_HMOVE, 8'h00);
          run_scene(5 * 456);
          xp = -1;
          for (x = 159; x >= 0; x = x - 1) if (lit(3, x)) xp = x;
          ck(xp >= 0, "T5L baseline: player not found on line 3");
          npix = xp + off - 2;
          for (kind = 0; kind < 2; kind = kind + 1)
            for (cw = 0; cw < 76; cw = cw + 1) begin
              dd = 3 * cw - 65 - npix;
              if (xp >= 0 && dd >= -3 && dd <= 4) begin
                clear_ops; mode = 0; junk_en = 0; setup_common; W(7, A_NUSIZ0, nzv); W(8, A_GRP0, 8'h80); W(9, A_HMP0, {hm[3:0], 4'h0});
                W(10, A_ENAM0, 8'h02); W(40, A_RESP0, 8'h00); W(76 + 3, A_HMOVE, 8'h00);
                if (kind == 0) begin W(152 + cw, 6'h28, 8'h02); W(228 + 10, 6'h28, 8'h00); end     // lock on line 2, HBLANK release on line 3
                else begin W(76 + 6, 6'h28, 8'h02); W(152 + cw, 6'h28, 8'h00); end               // locked on line 1, release on line 2
                run_scene(5 * 456);
                if (kind == 0) mpos = (dd <= 1) ? xp + off : 2;
                else           mpos = (dd <= 0 || dd >= 2) ? xp + off : xp + off - 1;
                clear_sets; for (k3 = 0; k3 < wdt; k3 = k3 + 1) st[xp + k3 + 8] = 1; st[mpos + 8] = 1;
                check_row(3, -1, (kind == 0) ? "T5L lock window" : "T5L release window", nz * 100 + hm * 10 + dd + 3, cw);
                if (dd >= -1 && dd <= 2) hits[nz][hm][dd + 3] = hits[nz][hm][dd + 3] + 1;
                nsc = nsc + 1;
              end
            end
        end
      end
      // coverage: each of d = -1, 0, 1, 2 reached at every NUSIZ code (both kinds ran for each hit)
      for (nz = 0; nz < 3; nz = nz + 1) for (dd = -1; dd <= 2; dd = dd + 1) begin
        k3 = 0; for (hm = 0; hm < 3; hm = hm + 1) k3 = k3 + hits[nz][hm][dd + 3];
        ck(k3 > 0, "T5L: window offset d never reached for a NUSIZ code");
      end
      $display("T5L RESMP window scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    end

    // ------------------------------------------------------------------ T5C: NUSIZ copy enable at the step-out boundary (spec 6.5 "Start", chip-2600#342, #360)
    // Player P0, GRP0 = $80 (one pixel per copy), RESP0 never strobed: after rst the main copy is at pixel 3 on every line and the NUSIZ copies are at
    // 19, 35, 67 (counts 3, 7, 15), each 6 advances (= 6 pixels at 1x) after its step-out: step-out pixel so = 13, 29, 61.  A write in cycle c on line 1
    // holds from pixel s = 3c - 65 (4.3 C4), which is 1 mod 3.  To reach every residue, P0 is moved right by sh = 0, 1, 2 pixels first (HMP0 = $F0 / $E0 and
    // HMOVE at c = 10 on line 0: comb, before any visible region, so no pulse lands on the step-out clock); then main, copies and step-outs all sit sh later
    // and the write is at s - sh relative to the unmoved step-out, so every copy is hit at s - so in -1, 0, +1 (copy 15 also at 0 with sh = 0, c = 42).  Spec: which copies start is decided by NUSIZ D2-D0 in the step-out's own colour clock, in both directions,
    // so copy k is present iff the value held in pixel so_k enables it: B if s <= so_k, else A.  Copy enables: count 3 <- 001, 011; count 7 <- 010, 011, 110;
    // count 15 <- 100, 110.  All ordered pairs (A, B), A != B, over {000, 001, 010, 011, 100, 110, 101}, every cycle c with s within 5 of some so_k.
    // Exact column check when neither A nor B is 101.  With a 101 side the stretched start (+1) and width are not what is under test (6.5 "Start"
    // leaves the width to the live NUSIZ): there each copy region [f, f+2] must be lit iff the copy is expected, and nothing outside the main copy
    // region (3-7) and the copy regions may be lit.  Merged HMOVE pair on the step-out clock: not covered here (needs a pulse-pair hand derivation).
    begin : t5c
      integer ia, ib, sh, kc, so, f, ok, cwn, sw, ex, nn, anyl, outl, xx2, bad2, ci, covg [0:2][0:2];
      reg [2:0] va, vb;
      reg ea, eb;
      reg [0:2] expc;
      nsc = 0;
      for (kc = 0; kc < 3; kc = kc + 1) for (ci = 0; ci < 3; ci = ci + 1) covg[kc][ci] = 0;
      for (sh = 0; sh < 3; sh = sh + 1) for (ia = 0; ia < 7; ia = ia + 1) for (ib = 0; ib < 7; ib = ib + 1) if (ia != ib) begin
        case (ia) 0: va = 3'b000; 1: va = 3'b001; 2: va = 3'b010; 3: va = 3'b011; 4: va = 3'b100; 5: va = 3'b110; default: va = 3'b101; endcase
        case (ib) 0: vb = 3'b000; 1: vb = 3'b001; 2: vb = 3'b010; 3: vb = 3'b011; 4: vb = 3'b100; 5: vb = 3'b110; default: vb = 3'b101; endcase
        for (cwn = 22; cwn <= 52; cwn = cwn + 1) begin
          sw = 3 * cwn - 65 - sh; ok = 0;
          for (kc = 0; kc < 3; kc = kc + 1) begin so = (kc == 0) ? 13 : (kc == 1) ? 29 : 61; if (sw >= so - 5 && sw <= so + 5) ok = 1; end
          if (ok) begin
            clear_ops; mode = 0; junk_en = 0; setup_common;
            W(7, A_NUSIZ0, {5'b0, va}); W(8, A_GRP0, 8'h80); if (sh != 0) begin W(9, A_HMP0, (sh == 1) ? 8'hF0 : 8'hE0); W(10, A_HMOVE, 8'h00); end W(76 + cwn, A_NUSIZ0, {5'b0, vb});
            run_scene(4 * 456);
            for (nn = 1; nn <= 2; nn = nn + 1) begin
              clear_sets; st[3 + sh + 8] = 1;
              for (kc = 0; kc < 3; kc = kc + 1) begin
                so = (kc == 0) ? 13 : (kc == 1) ? 29 : 61; f = so + 6;
                case (kc) 0: begin ea = (va == 3'b001 || va == 3'b011); eb = (vb == 3'b001 || vb == 3'b011); end
                          1: begin ea = (va == 3'b010 || va == 3'b011 || va == 3'b110); eb = (vb == 3'b010 || vb == 3'b011 || vb == 3'b110); end
                          default: begin ea = (va == 3'b100 || va == 3'b110); eb = (vb == 3'b100 || vb == 3'b110); end endcase
                ex = (nn == 2) ? eb : ((sw <= so) ? eb : ea);
                expc[kc] = ex[0];
                if (ex != 0) st[f + sh + 8] = 1;
                if (nn == 1 && sw >= so - 3 && sw <= so + 3 && eb != ea) begin
                  ci = (sw < so) ? 0 : (sw == so ? 1 : 2);
                  covg[kc][ci] = covg[kc][ci] + 1;
                end
              end
              if (va != 3'b101 && vb != 3'b101) check_row(nn, -1, "T5C copy enable", sh * 100 + ia * 10 + ib, cwn);
              else begin
                bad2 = 0;
                for (xx2 = 0; xx2 < 160; xx2 = xx2 + 1) begin
                  outl = lit(nn, xx2);
                  if (!(xx2 >= 3 + sh && xx2 <= 7 + sh) && !(xx2 >= 19 + sh && xx2 <= 21 + sh) && !(xx2 >= 35 + sh && xx2 <= 37 + sh) && !(xx2 >= 67 + sh && xx2 <= 69 + sh) && outl) bad2 = bad2 + 1;
                end
                for (kc = 0; kc < 3; kc = kc + 1) begin
                  f = ((kc == 0) ? 13 : (kc == 1) ? 29 : 61) + 6;
                  anyl = lit(nn, f + sh) | lit(nn, f + sh + 1) | lit(nn, f + sh + 2);
                  if ((anyl != 0) != expc[kc]) bad2 = bad2 + 1;
                end
                nchk = nchk + 1;
                if (bad2 != 0) begin fails = fails + 1; if (fails <= 80) $display("FAIL: T5C copy enable (101 side) line %0d A=%0d B=%0d c=%0d: %0d region(s) wrong", nn, va, vb, cwn, bad2); end
              end
            end
            nsc = nsc + 1;
          end
        end
      end
      for (kc = 0; kc < 3; kc = kc + 1) for (ci = 0; ci < 3; ci = ci + 1) ck(covg[kc][ci] > 0, "T5C: window position (before/at/after step-out, each copy) never reached");
      $display("T5C copy-enable scenes: %0d  fails=%0d checks=%0d", nsc, fails, nchk);
    end

    t5e_run;
    t5g_run;
    t5h_run;
    $display("checks: %0d  failures: %0d", nchk, fails);
    if (fails == 0) $display("PASS"); else $display("FAIL: %0d of %0d checks", fails, nchk);
    $finish;
  end
endmodule
