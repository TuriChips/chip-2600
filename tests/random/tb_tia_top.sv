// Top-level tick-contract bench (chip-2600#128, spec 4.3 C1-C6): drives `tia` from a per-CPU-cycle bus stimulus and dumps one line per model tick.
// Stim line (hex), one per CPU cycle k:  cs rw a d  ga gd   (cs/rw/a/d valid in the Phi2 = 1 ticks 6k+3..6k+5; ga/gd = garbage on a, d in the other ticks)
// Convention: inputs change 1 ns after each posedge, outputs are sampled 4 ns after it (mid-tick), so "value in tick t" = sample t.
// Phi2 is generated from the DUT's own SHB origin (C1): 0 until the first SHB rise; tick 0 = first tick with shb = 1; phi2 = 1 in ticks 6c+3..6c+5.
// Out line (hex): t  strobes{cxclr hmclr hmove resbl resm1 resm0 resp1 resp0 rsync wsync}  colup0 grp0 hmp0 pf1  d_oe d_out  syn blk lum col  q_p0  shb
// Hierarchical names default to Zura's PR #121 tia.v; override with -D (e.g. -DSTB_WSYNC=dut.u_regs.wsync_s).
`timescale 1ns/1ps
`ifndef STB_SHB
 `define STB_SHB dut.shb
 `define STB_WSYNC dut.wsync_s
 `define STB_RSYNC dut.rsync_s
 `define STB_RESP0 dut.resp0_s
 `define STB_RESP1 dut.resp1_s
 `define STB_RESM0 dut.resm0_s
 `define STB_RESM1 dut.resm1_s
 `define STB_RESBL dut.resbl_s
 `define STB_HMOVE dut.hmove_s
 `define STB_HMCLR dut.hmclr_s
 `define STB_CXCLR dut.cxclr_s
 `define STB_COLUP0 dut.colup0
 `define STB_GRP0 dut.grp0_new
 `define STB_HMP0 dut.hmp0
 `define STB_PF1 dut.pf1
 `define STB_QP0 dut.u_pos_p0.q
`endif
module tb_tia_top;
  reg clk = 0, rst = 0, phi2 = 0, rw = 1; reg [3:0] cs = 4'b0100 ^ 4'b0100; reg [5:0] a = 0; reg [7:0] d = 0; reg [5:0] inpt = 6'h3f;
  wire phi0, rdy, syn, blk; wire [1:0] d_out, d_oe; wire [2:0] lum; wire [3:0] col, aud0, aud1;
  tia dut (.clk(clk), .rst(rst), .phi0(phi0), .phi2(phi2), .cs(cs), .rw(rw), .a(a), .d_in(d), .d_out(d_out), .d_oe(d_oe), .rdy(rdy),
           .syn(syn), .blk(blk), .lum(lum), .col(col), .aud0(aud0), .aud1(aud1), .inpt(inpt));
  integer fi, fo, n, ncyc, t, k, rc, org; reg [1023:0] sf, of;
  reg [3:0] scs [0:65535]; reg srw [0:65535]; reg [5:0] sa [0:65535]; reg [7:0] sd [0:65535]; reg [5:0] sga [0:65535]; reg [7:0] sgd [0:65535];
  integer v0, v1, v2, v3, v4, v5;
  initial begin
    if (!$value$plusargs("STIM=%s", sf) || !$value$plusargs("OUT=%s", of) || !$value$plusargs("N=%d", ncyc)) begin $display("need +STIM +OUT +N"); $finish; end
    fi = $fopen(sf, "r"); fo = $fopen(of, "w");
    for (k = 0; k < ncyc; k = k + 1) begin
      rc = $fscanf(fi, "%h %h %h %h %h %h\n", v0, v1, v2, v3, v4, v5);
      scs[k] = v0; srw[k] = v1; sa[k] = v2; sd[k] = v3; sga[k] = v4; sgd[k] = v5;
    end
    rst = 1; #5 clk = 1; #5 clk = 0; rst = 0;
    org = -1; t = 0;
    // free-run to the first SHB rise (one reset line is at most a few hundred ticks)
    while (org < 0 && t < 3000) begin
      #5 clk = 1; #1 phi2 = 0; cs = 4'b1111; rw = 1; #3
      if (`STB_SHB === 1'b1) org = 0;
      #1 clk = 0; #5; t = t + 1;
    end
    // tick 0 was the sample just taken; now run ticks 1 .. 6*ncyc+5
    t = 0;
    emit(0);
    for (t = 1; t < 6 * ncyc + 3; t = t + 1) begin
      #5 clk = 1; #1 drive(t); #3 emit(t); #1 clk = 0; #5;
    end
    $fclose(fo); $finish;
  end
  task drive(input integer tt);
    integer c;
    begin
      phi2 = ((tt % 6) >= 3);
      c = (tt - 3) / 6;
      if (tt >= 3 && (tt % 6) >= 3 && c < ncyc) begin cs = scs[c]; rw = srw[c]; a = sa[c]; d = sd[c]; end
      else if (tt >= 3 && c < ncyc) begin cs = scs[c] ^ 4'hf; rw = ~srw[c]; a = sga[c]; d = sgd[c]; end
      else begin cs = 4'b1111; rw = 1; a = 6'h3f; d = 8'h00; end
    end
  endtask
  task emit(input integer tt);
    begin
      $fwrite(fo, "%0d %03h %02h %02h %01h %02h %01h %01h %01h %01h %01h %01h %01h %01h\n", tt,
        {`STB_CXCLR, `STB_HMCLR, `STB_HMOVE, `STB_RESBL, `STB_RESM1, `STB_RESM0, `STB_RESP1, `STB_RESP0, `STB_RSYNC, `STB_WSYNC},
        `STB_COLUP0, `STB_GRP0, `STB_HMP0, `STB_PF1, d_oe, d_out, syn, blk, lum, col, `STB_QP0, `STB_SHB);
    end
  endtask
endmodule
