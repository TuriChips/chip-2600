// S1 board tests for module `a2600` (spec 8.1, 8.2 S1), chip-2600#148.  Written from the spec (2.3 ports, 8.1, 6.1, 6.8, 7.1,
// 7.2), not from rtl/top.v.  It sees only the 2.3 ports: the cartridge port (this bench is the cartridge), the idle/non-idle
// switch inputs, the video pins and the CPU-bus taps (a, d, rw, cyc).
// How it works: each test is a 6507 program built by the tasks below into the cartridge image, run from `rst`.  The bus taps
// are logged as CPU cycles: one per tick with `cyc` = 1, taking a, rw and d together in that tick (spec 2.3, #155).
// An oracle written from spec 8.1 then walks every logged cycle after the reset vector read and checks every read value:
//   cart (A12 = 1): the cartridge byte; TIA (A12 = 0, A7 = 0): D7/D6 from the TIA (spec 6.1, 6.8), every other bit = bus residue
//   (the value of the previous cycle); RAM (A12 = 0, A7 = 1, A9 = 0): the byte last written; RIOT I/O (A9 = 1): SWCHA/SWCHB/DDRs
//   (INTIM after a /1024 write).  It also checks that the data accesses are exactly the ones the program makes, in order, so a
//   test cannot pass by never doing its access.  TIA write decode is observed on the video pins (COLUBK, $09), per case.
// Plusargs: +cart2k (2 KB image), +dtap=<n> (take d n clocks before the cyc tick; 0 = spec), +v (print every checked cycle).
`timescale 1ns/1ps
module tb_board;
  reg clk = 0, rst = 1; always #1 clk = ~clk;
  reg [7:0] rom [0:4095]; reg cart2k = 0;
  wire [11:0] cart_a; wire [7:0] cart_d = cart2k ? rom[{1'b0, cart_a[10:0]}] : rom[cart_a];  // always driven, even when A12 = 0
  reg [7:0] swcha_in = 8'hFF, swchb_in = 8'h0B; reg [5:0] inpt = 6'h3F;                       // idle (spec 8.1)
  wire syn, blk; wire [2:0] lum; wire [3:0] col, aud0, aud1; wire [12:0] a; wire [7:0] d; wire rw, cyc;
  a2600 dut (.clk(clk), .rst(rst), .cart_a(cart_a), .cart_d(cart_d), .swcha_in(swcha_in), .swchb_in(swchb_in), .inpt(inpt),
             .syn(syn), .blk(blk), .lum(lum), .col(col), .aud0(aud0), .aud1(aud1), .a(a), .d(d), .rw(rw), .cyc(cyc));
  function [7:0] rom_rd(input [11:0] ca); rom_rd = cart2k ? rom[{1'b0, ca[10:0]}] : rom[ca]; endfunction

  integer errors = 0, nprog = 0, dtap = 0, verbose = 0; reg bad_prog;
  // ---------------- program builder ----------------
  integer pc, ne, codelen; reg [15:0] cbase; reg [7:0] regA, regX, regY;
  reg [12:0] ex_a [0:2047]; reg ex_rw [0:2047]; reg [7:0] ex_d [0:2047]; reg ex_lnk [0:2047]; reg [15:0] scell = 16'h00FF;
  task begin_prog(input [15:0] base); begin pc = 0; ne = 0; cbase = base; regA = 0; regX = 0; regY = 0; end endtask
  task emit(input [7:0] b); begin rom[pc] = b; pc = pc + 1; end endtask
  task expect_acc(input [15:0] ad, input r, input [7:0] wd); begin ex_a[ne] = ad[12:0]; ex_rw[ne] = r; ex_d[ne] = wd; ex_lnk[ne] = 0; ne = ne + 1; end endtask
  task lda_i(input [7:0] v); begin emit(8'hA9); emit(v); regA = v; end endtask
  task ldx_i(input [7:0] v); begin emit(8'hA2); emit(v); regX = v; end endtask
  task ldy_i(input [7:0] v); begin emit(8'hA0); emit(v); regY = v; end endtask
  task lda_a(input [15:0] ad); begin emit(8'hAD); emit(ad[7:0]); emit(ad[15:8]); expect_acc(ad, 1, 0); end endtask
  task sta_a(input [15:0] ad); begin emit(8'h8D); emit(ad[7:0]); emit(ad[15:8]); expect_acc(ad, 0, regA); end endtask
  // STA scell whose data must equal the value the tap logged for the preceding data read: the store proves the CPU itself received
  // that value (the d tap and the core's input are different nets on the real top; a load whose result is never used proves nothing).
  task sta_link; begin emit(8'h8D); emit(scell[7:0]); emit(scell[15:8]); expect_acc(scell, 0, 0); ex_lnk[ne-1] = 1; end endtask
  task lda_as(input [15:0] ad); begin lda_a(ad); sta_link; end endtask
  task lda_ax(input [15:0] base); reg [15:0] eff; begin   // page cross: the 6502 reads {base hi, low byte of the sum} first
    emit(8'hBD); emit(base[7:0]); emit(base[15:8]); eff = base + regX;
    if (base[7:0] + regX > 255) expect_acc({base[15:8], eff[7:0]}, 1, 0);
    expect_acc(eff, 1, 0); end endtask
  task lda_indy(input [7:0] zp, input [15:0] ptr); reg [15:0] eff; begin   // reads zp, zp+1 (RAM), [page-cross dummy], target
    emit(8'hB1); emit(zp); expect_acc({8'h00, zp}, 1, 0); expect_acc({8'h00, zp} + 16'd1, 1, 0);
    eff = ptr + regY; if (ptr[7:0] + regY > 255) expect_acc({ptr[15:8], eff[7:0]}, 1, 0);
    expect_acc(eff, 1, 0); end endtask
  task lda_axs(input [15:0] base); begin lda_ax(base); sta_link; end endtask
  task lda_indys(input [7:0] zp, input [15:0] ptr); begin lda_indy(zp, ptr); sta_link; end endtask
  task end_prog; reg [15:0] t16; begin t16 = cbase + pc; emit(8'h4C); emit(t16[7:0]); emit(t16[15:8]); end endtask   // JMP *
  // ---------------- capture ----------------
  reg capturing = 0, have_prev = 0; reg [12:0] pa; reg prw; reg [7:0] dring [0:7]; integer j;
  reg [12:0] lg_a [0:16383]; reg lg_rw [0:16383]; reg [7:0] lg_d [0:16383]; integer nlog = 0;
  integer tclk = 0; reg aud_en = 0; reg [3:0] aud_v; reg aud_ch; integer aud_hit = 0, aud_bad = 0; reg vid_en = 0; reg [6:0] vid_expect; integer vid_n = 0, vid_bad = 0, vid_from = 300;
  always @(posedge clk) if (capturing) begin
    tclk = tclk + 1;
    for (j = 7; j > 0; j = j - 1) dring[j] = dring[j-1]; dring[0] = d;
    if (cyc === 1'b1) begin lg_a[nlog] = a; lg_rw[nlog] = rw; lg_d[nlog] = dring[dtap]; nlog = nlog + 1; end   // one cycle per cyc tick (spec 2.3 debug-tap timing)
    if (aud_en && tclk >= vid_from) begin if ((aud_ch ? aud1 : aud0) === aud_v) aud_hit = aud_hit + 1; else if ((aud_ch ? aud1 : aud0) !== 4'h0) aud_bad = aud_bad + 1; end   // level is V or 0 (spec 6.10, D5)
    if (vid_en && tclk >= vid_from && blk === 1'b0) begin vid_n = vid_n + 1; if ({col, lum} !== vid_expect) vid_bad = vid_bad + 1; end
  end
  // ---------------- oracle ----------------
  reg [7:0] ram [0:127]; reg ram_known [0:127]; reg [7:0] tim_n; reg tim_known; integer tim_i, ii;
  task fail(input string name, input string why); begin if (!bad_prog) $display("FAIL: S1 %0s: %0s", name, why); bad_prog = 1; end endtask
  task check(input string name);
    integer i, k, ncheck, ndata; reg started, isdata; reg [12:0] aa; reg r; reg [7:0] dd, res, lastrd, eb, ck, tm, tv; reg [3:0] n;
    begin
      bad_prog = 0; started = 0; k = 0; ncheck = 0; ndata = 0; tim_known = 0; res = 8'h00; lastrd = 8'h00;
      for (i = 0; i < 128; i = i + 1) ram_known[i] = 0;
      for (i = 0; i < nlog; i = i + 1) begin
        aa = lg_a[i]; r = lg_rw[i]; dd = lg_d[i];
        if (!started) begin if (aa === 13'h1FFD && r === 1'b1) started = 1; res = dd; end
        else begin
          ncheck = ncheck + 1;
          isdata = !(aa[12] && aa[10:0] < codelen);
          if (isdata) begin
            ndata = ndata + 1;
            if (k >= ne) fail(name, $sformatf("unexpected data access a=%h rw=%b (cycle %0d)", aa, r, i));
            else begin
              if (aa !== ex_a[k] || r !== ex_rw[k]) fail(name, $sformatf("data access %0d: got a=%h rw=%b, program makes a=%h rw=%b (cycle %0d)", k, aa, r, ex_a[k], ex_rw[k], i));
              else if (!r && dd !== (ex_lnk[k] ? lastrd : ex_d[k])) fail(name, $sformatf("write at a=%h: d=%h, program writes %h%0s (cycle %0d)", aa, dd, ex_lnk[k] ? lastrd : ex_d[k], ex_lnk[k] ? " (the value the preceding read showed on the tap: the CPU received something else)" : "", i));
              k = k + 1;
            end
            if (r) lastrd = dd;
          end
          if (r) begin
            ck = 8'hFF; eb = 8'h00;
            if (aa[12]) eb = rom_rd(aa[11:0]);                                   // cartridge: cart_d
            else if (!aa[7]) begin                                                 // TIA: D7/D6 from it (6.1), the rest residue
              n = aa[3:0]; tm = (n <= 7) ? 8'hC0 : (n <= 13) ? 8'h80 : 8'h00;
              tv = (n >= 8 && n <= 13) ? {inpt[n - 4'd8], 7'd0} : 8'h00;         // CX* = 0 after rst, INPTn D7 = pin (6.8, VBLANK = 0)
              eb = (res & ~tm) | (tv & tm); if (n == 6) ck = 8'hBF;               // CXBLPF D6: [check] in 6.1
            end else if (!aa[9]) begin
              if (ram_known[aa[6:0]]) eb = ram[aa[6:0]]; else ck = 8'h00;          // RAM
            end else if (!aa[2]) eb = (aa[1:0] == 2'd0) ? swcha_in : (aa[1:0] == 2'd2) ? swchb_in : 8'h00;  // SWCHA, DDRA, SWCHB, DDRB (DDRs 0 after res_n)
            else if (!aa[0] && tim_known && (i - tim_i) < 900) eb = tim_n - 8'd1;  // INTIM within 1024 pulses of a /1024 write (7.2)
            else ck = 8'h00;
            if (^dd === 1'bx) fail(name, $sformatf("X/Z on d, read a=%h (cycle %0d)", aa, i));
            else if (((dd ^ eb) & ck) !== 8'h00) fail(name, $sformatf("read a=%h: d=%h expected %h (mask %h, bus residue before it %h, cycle %0d)", aa, dd, eb, ck, res, i));
            if (verbose) $display("  cyc %0d a=%h r d=%h exp=%h mask=%h res=%h", i, aa, dd, eb, ck, res);
          end else begin
            if (!aa[12] && aa[7] && !aa[9]) begin ram[aa[6:0]] = dd; ram_known[aa[6:0]] = 1; end
            if (!aa[12] && aa[7] && aa[9] && aa[4] && aa[2] && aa[1:0] == 2'd3) begin tim_n = dd; tim_known = 1; tim_i = i; end
            if (verbose) $display("  cyc %0d a=%h w d=%h", i, aa, dd);
          end
          res = dd;
        end
      end
      if (!started) fail(name, "the reset vector was never read ($1FFD)");
      else if (k < ne) fail(name, $sformatf("only %0d of the program's %0d data accesses happened", k, ne));
      if (aud_en) begin
        if (aud_bad != 0) fail(name, $sformatf("aud%0d showed a level other than 0 or %0d on %0d samples", aud_ch, aud_v, aud_bad));
        else if (aud_hit < 50) fail(name, $sformatf("aud%0d never reached %0d (%0d samples)", aud_ch, aud_v, aud_hit));
      end
      if (vid_en) begin
        if (vid_n < 50) fail(name, $sformatf("only %0d visible samples", vid_n));
        else if (vid_bad != 0) fail(name, $sformatf("video {col,lum} != %b on %0d of %0d visible samples (last {col,lum}=%b)", vid_expect, vid_bad, vid_n, {col, lum}));
      end
      nprog = nprog + 1;
      if (!bad_prog) $display("ok S1 %0s (%0d cycles checked, %0d data accesses)", name, ncheck, ndata); else errors = errors + 1;
    end
  endtask
  task run(input string name, input integer extra_clks);
    begin
      codelen = pc; if (codelen > 2000) begin $display("FAIL: program %0s too long (%0d, max 2000)", name, codelen); errors = errors + 1; end
      nlog = 0; have_prev = 0; tclk = 0; vid_n = 0; vid_bad = 0; aud_hit = 0; aud_bad = 0; capturing = 0;
      @(negedge clk); rst = 1; repeat (40) @(negedge clk); capturing = 1; rst = 0;
      repeat ((2 * pc + 2 * ne + 60) * 6 + 120 + extra_clks) @(negedge clk);
      capturing = 0; if (verbose) for (j = 0; j < nlog && j < 20; j = j + 1) $display("LOG %0d a=%h rw=%b d=%h", j, lg_a[j], lg_rw[j], lg_d[j]); check(name); vid_en = 0; aud_en = 0;
    end
  endtask
  task set_in(input [7:0] sa, input [7:0] sb, input [5:0] ip); begin @(negedge clk); swcha_in = sa; swchb_in = sb; inpt = ip; end endtask
  task set_cart(input two_k); begin cart2k = two_k; end endtask
  // ---------------- tests ----------------
  function [15:0] ram_mir(input integer i, input integer m);   // RAM byte i via mirror m: A8, A10, A11 (A9 stays 0, A12 = 0)
    ram_mir = 16'h0080 + i[6:0] + (m[0] ? 16'h0100 : 0) + (m[1] ? 16'h0400 : 0) + (m[2] ? 16'h0800 : 0); endfunction
  function [7:0] rval(input integer i); rval = (i * 5 + 8'h33) & 8'hFF; endfunction
  integer t, u, v, w; reg [15:0] ad;
  reg [15:0] wl [0:7]; reg [15:0] rl [0:9]; reg [15:0] ml [0:11]; reg [15:0] il [0:8]; reg [7:0] hv [0:3];
  integer mode;
  task prog_ram(input integer lo, input integer hi, input string name);
    begin
      begin_prog(16'hF000); scell = (lo == 0) ? 16'h00FF : 16'h0080;
      for (t = lo; t < hi; t = t + 1) begin lda_i(rval(t)); sta_a(ram_mir(t, t & 7)); end
      for (t = lo; t < hi; t = t + 1) lda_as(ram_mir(t, (t + 3) & 7));
      // RIOT register writes (timer, edge control) must not reach the RAM cell whose A0-A6 they share
      lda_i(8'hEE);
      if (lo == 0) begin sta_a(16'h0294); sta_a(16'h0295); sta_a(16'h0296); sta_a(16'h0297); sta_a(16'h0284); sta_a(16'h0285); end
      else         begin sta_a(16'h02D4); sta_a(16'h02D5); sta_a(16'h02D6); sta_a(16'h02D7); sta_a(16'h02C4); sta_a(16'h02C5); end
      for (t = 0; t < 4; t = t + 1) lda_as(ram_mir(lo + 8'h14 + t, 5));
      lda_as(ram_mir(lo + 4, 5)); lda_as(ram_mir(lo + 5, 5));
      end_prog; run(name, 0);
    end
  endtask
  task prog_tiav(input [15:0] ad, input [7:0] val, input sel);
    begin
      begin_prog(16'hF000); lda_i(val); sta_a(ad); end_prog;
      vid_en = 1; vid_from = 500; vid_expect = sel ? val[7:1] : 7'b0;
      run($sformatf("TIA write COLUBK=$%02h via $%04h: %0s", val, ad, sel ? "selected" : "not selected"), 700);
    end
  endtask
  task prog_tia(input [15:0] ad, input sel); prog_tiav(ad, 8'h5A, sel); endtask
  // AUDC = 4 (pure tone, so the level toggles), then AUDVn at `ad` (TIA A0-A5 = $19 / $1A, or an unassigned address that must do nothing): aud0/aud1 is 0 or V, and reaches V.
  task prog_aud(input [15:0] ad, input ch, input [3:0] v, input sel);
    begin
      begin_prog(16'hF000); lda_i(8'h04); sta_a(ch ? 16'h0016 : 16'h0015); lda_i({4'hA, v}); sta_a(ad); end_prog;   // AUDC = 4: toggles with AUDF = 0

      aud_en = 1; aud_ch = ch; aud_v = sel ? v : 4'h0; vid_from = 500;
      run($sformatf("TIA write AUDV%0d=$%h via $%04h: %0s", ch, v, ad, sel ? "selected" : "not selected"), 20000);
    end
  endtask
  function [7:0] colv(input integer k);   // 3 values; bit i (7..1) of value k = bit k of code (8 - i): every D7-D1 pair differs in some value
    integer i; reg [7:0] r; begin r = 0; for (i = 1; i < 8; i = i + 1) r[i] = ((8 - i) >> k) & 1; colv = r; end endfunction
  task prog_cart(input two_k, input string name);
    begin
      set_cart(two_k); begin_prog(two_k ? 16'hF800 : 16'hF000);
      for (t = 0; t < 24; t = t + 1) begin lda_as(16'hF400 + t * 13); lda_as(16'hFC00 + t * 13); lda_as(16'hF500 + t * 7 + 16'h0200 * (t & 1)); end
      lda_i(8'h11); sta_a(16'h0090); lda_i(8'h22); sta_a(16'h1490); sta_a(16'h1410); sta_a(16'h17D0); lda_as(16'h0090); // writes to the cartridge do nothing
      lda_as(16'hF400); lda_as(16'hFC00);
      end_prog; run(name, 0); set_cart(0);
    end
  endtask
  task prog_io(input string name);
    begin
      begin_prog(16'hF000);
      for (t = 0; t < 12; t = t + 1) for (u = 0; u < 4; u = u + 1) lda_as(16'h0280 + u + ml[t]);
      for (t = 0; t < 6; t = t + 1) for (u = 0; u < 9; u = u + 1) lda_as(16'h0008 + t + il[u]);     // INPT0-INPT5 and mirrors
      end_prog; run(name, 0);
    end
  endtask
  task prog_resid(input string name);
    begin
      begin_prog(16'hF000);
      for (t = 32; t < 128; t = t + 1) begin ldx_i(t); lda_axs(16'hFFE0); end      // dummy read of cart byte (the residue), then a TIA read
      for (t = 0; t < 16; t = t + 1) begin   // the residue is a RAM byte read just before the TIA read ({hi, lo} wraps to A12 = 0)
        lda_i(t + 16 * (t & 3)); sta_a(16'h0080); lda_i(hv[t & 3]); sta_a(16'h0081); ldy_i(0);
        lda_indys(8'h80, {hv[t & 3], 8'h00} + t + 16 * (t & 3));
      end
      end_prog; run(name, 0);
    end
  endtask
  task prog_timer(input string name);
    begin
      begin_prog(16'hF000);
      for (t = 0; t < 8; t = t + 1) for (u = 0; u < 10; u = u + 1) begin lda_i(((t * 10 + u) * 37 + 5) & 8'hFF); sta_a(wl[t]); lda_as(rl[u]); end
      end_prog; run(name, 0);
    end
  endtask
  initial begin
    for (t = 0; t < 4096; t = t + 1) rom[t] = (t * 167 + (t >> 8) * 77 + (t >> 11) * 41 + 13) & 8'hFF;
    rom[12'h7FC] = 8'h00; rom[12'h7FD] = 8'hF8; rom[12'hFFC] = 8'h00; rom[12'hFFD] = 8'hF0;
    if ($value$plusargs("dtap=%d", dtap)); if ($test$plusargs("v")) verbose = 1;
    hv[0] = 8'hC1; hv[1] = 8'hE3; hv[2] = 8'hCD; hv[3] = 8'hEF;
    wl[0] = 16'h0297; wl[1] = 16'h029F; wl[2] = 16'h02B7; wl[3] = 16'h02D7; wl[4] = 16'h0397; wl[5] = 16'h0697; wl[6] = 16'h0A97; wl[7] = 16'h0FFF;
    rl[0] = 16'h0284; rl[1] = 16'h0286; rl[2] = 16'h028C; rl[3] = 16'h0294; rl[4] = 16'h02A4; rl[5] = 16'h02C4; rl[6] = 16'h0384; rl[7] = 16'h0684; rl[8] = 16'h0A84; rl[9] = 16'h0FFE;
    ml[0] = 16'h0000; ml[1] = 16'h0008; ml[2] = 16'h0010; ml[3] = 16'h0020; ml[4] = 16'h0040; ml[5] = 16'h0100; ml[6] = 16'h0400; ml[7] = 16'h0800;
    ml[8] = 16'h0078; ml[9] = 16'h0D00; ml[10] = 16'h0D78; ml[11] = 16'h0510;
    il[0] = 16'h0000; il[1] = 16'h0010; il[2] = 16'h0020; il[3] = 16'h0040; il[4] = 16'h0100; il[5] = 16'h0200; il[6] = 16'h0400; il[7] = 16'h0800; il[8] = 16'h0F70;
    for (t = 0; t < 8; t = t + 1) dring[t] = 0;
    // --- RAM and RIOT mirrors (8.1)
    prog_ram(0, 64, "RAM bytes 0-63 (write via one mirror, read via another)");
    prog_ram(64, 128, "RAM bytes 64-127 (write via one mirror, read via another)");
    // --- TIA write decode (8.1): selected = A12 0, A7 0 (A6, A8-A11 free); everything else must not reach the TIA
    prog_tia(16'h0009, 1); prog_tia(16'h0049, 1); prog_tia(16'h0109, 1); prog_tia(16'h0209, 1); prog_tia(16'h0409, 1);
    prog_tia(16'h0809, 1); prog_tia(16'h0F49, 1); prog_tia(16'h0E09, 1);
    prog_tia(16'h0089, 0); prog_tia(16'h0189, 0); prog_tia(16'h0489, 0); prog_tia(16'h0889, 0); prog_tia(16'h0F89, 0);
    prog_tia(16'h0289, 0); prog_tia(16'h028D, 0); prog_tia(16'h0689, 0); prog_tia(16'h0E8D, 0);
    prog_tia(16'h1009, 0); prog_tia(16'h1049, 0); prog_tia(16'h1089, 0); prog_tia(16'h1209, 0); prog_tia(16'h1FC9, 0); prog_tia(16'h1189, 0);
    // --- TIA write data D7-D1 (COLUBK) and address A4/A5/A3-A0 (AUDV0/1, 6.10), D0 via AUDV
    for (t = 0; t < 3; t = t + 1) prog_tiav(16'h0009, colv(t), 1);
    prog_tiav(16'h0029, 8'h5A, 0); prog_tiav(16'h0039, 8'h5A, 0); prog_tiav(16'h0019, 8'h5A, 0);     // A5, A5+A4, A4 alone: not COLUBK
    prog_aud(16'h0019, 0, 4'h5, 1); prog_aud(16'h0019, 0, 4'hA, 1); prog_aud(16'h0019, 0, 4'h3, 1); prog_aud(16'h0019, 0, 4'hC, 1);
    prog_aud(16'h001A, 1, 4'h5, 1); prog_aud(16'h001A, 1, 4'hA, 1); prog_aud(16'h001A, 1, 4'h9, 1);
    prog_aud(16'h0029, 0, 4'h5, 0); prog_aud(16'h0039, 0, 4'h5, 0); prog_aud(16'h000B, 0, 4'h5, 0);  // $29/$39 are not AUDV0; REFP0 ($0B) does not make sound
    // --- cartridge: 4 KB (A11 distinguishes) and 2 KB image mirrored, writes ignored
    prog_cart(0, "cartridge reads, 4 KB image ($F400+k and $FC00+k differ)");
    prog_cart(1, "cartridge reads, 2 KB image mirrored ($F800 alias is the code, $F400 = $FC00)");
    // --- RIOT I/O mirrors and idle inputs (8.1), then non-idle values
    prog_io("RIOT I/O and INPTn reads, idle inputs (swcha $FF, swchb $0B, inpt all 1)");
    set_in(8'hA5, 8'h5A, 6'b010101); prog_io("RIOT I/O and INPTn reads, swcha $A5, swchb $5A, inpt 010101");
    set_in(8'h5A, 8'hA5, 6'b101010); prog_io("RIOT I/O and INPTn reads, swcha $5A, swchb $A5, inpt 101010");
    set_in(8'hFF, 8'h0B, 6'h3F);
    // --- bus residue
    prog_resid("bus residue: TIA reads after a cart byte and after a RAM byte, idle inputs");
    set_in(8'hFF, 8'h0B, 6'b010101); prog_resid("bus residue: TIA reads, inpt 010101");
    set_cart(1); set_in(8'hFF, 8'h0B, 6'h3F); prog_resid("bus residue: TIA reads, 2 KB image"); set_cart(0);
    // --- RIOT timer write/read decode
    prog_timer("RIOT timer: /1024 write and INTIM read via mirrors");
    if (errors == 0) $display("PASS: S1 board, %0d programs", nprog); else $display("FAIL: S1 board, %0d of %0d programs failed", errors, nprog);
    $finish;
  end
endmodule
