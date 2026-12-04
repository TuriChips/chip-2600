// SingleStepTests 65x02 cross-check of the core copy m6502 (spec §9 item 2: a cross-check, not acceptance).
// Per test the core is loaded with the vector's PC/A/X/Y/S/P by a setup program fed from a cycle-indexed stream (no hierarchical pokes),
// the vector's RAM serves the instruction under test, and an epilogue stream stores P, A, X, Y, S (bus writes) and shows the final PC (address
// of the next fetch). Compared: every bus cycle (address, data, read/write), final registers (P masked 0xCF: B and bit 5 aren't stored bits),
// and no read of an address the vector doesn't list. After a failing test the core is reset so errors don't cascade.
// Plusargs: +VEC=<file> +OP=<hex opcode, for the report>. ce is tied to 1.
`timescale 1ns/1ps
module tb_sst;
  reg clk = 0, res_n = 0; always #5 clk = ~clk;
  wire [15:0] a; wire [7:0] d_out; wire d_oe, rw, sync; reg [7:0] d_in = 0;
  m6502 dut (.clk(clk), .ce(1'b1), .res_n(res_n), .a(a), .d_in(d_in), .d_out(d_out), .d_oe(d_oe), .rw(rw), .sync(sync), .rdy(1'b1), .irq_n(1'b1), .nmi_n(1'b1), .so_n(1'b1));
  reg [7:0] mem [0:65535]; reg valid [0:65535];
  integer fd, r, ntest = 0, nfail = 0, k, c, nc, nr, stray, bad, shown = 0;
  integer pc, s, ra, x, y, p, fpc, fs, fa, fx, fy, fp;
  integer ca [0:63]; integer cv [0:63]; integer cr [0:63];
  integer ua [0:127]; integer uv [0:127]; integer wr_a [0:63]; integer nwr;
  integer gpc, gp, ga, gx, gy, gs; reg [7:0] stream [0:63]; integer ls, le; reg [7:0] ep [0:31];
  reg [1023:0] vecf; reg [31:0] opn; integer touched [0:255]; integer nt; reg [8*240-1:0] why;
  task cyc;   // one bus cycle: wait for the clock, then drive d_in for the cycle that is now on the bus
    input integer mode; input [7:0] sb; begin
      @(posedge clk); #1;
      if (mode == 1) d_in = sb;
      else if (mode == 2) begin if (rw) begin if (!valid[a]) stray = stray + 1; d_in = mem[a]; end else begin mem[a] = d_out; valid[a] = 1; touched[nt] = a; nt = nt + 1; end end
      else d_in = (a == 16'hFFFC) ? 8'h00 : (a == 16'hFFFD) ? 8'h02 : 8'h00;
    end endtask
  task do_reset; begin
    res_n = 0; repeat (12) cyc(0, 0); res_n = 1;
    while (!(sync && rw)) cyc(0, 0);   // first fetch has been presented; its data comes from the stream: re-enter at index 0
    cyc_pending = 1;
  end endtask
  reg cyc_pending = 0;
  // the stream: every read cycle's data; write cycles ignore d_in
  task build_setup; integer i; begin
    i = 0;
    stream[i]=8'hA2; i=i+1; stream[i]=s; i=i+1;                    // LDX #s
    stream[i]=8'h9A; i=i+1; stream[i]=0; i=i+1;                    // TXS
    stream[i]=8'hA9; i=i+1; stream[i]=p; i=i+1;                    // LDA #p
    stream[i]=8'h48; i=i+1; stream[i]=0; i=i+1; stream[i]=0; i=i+1; // PHA
    stream[i]=8'hA2; i=i+1; stream[i]=x; i=i+1;                    // LDX #x
    stream[i]=8'hA0; i=i+1; stream[i]=y; i=i+1;                    // LDY #y
    stream[i]=8'hA9; i=i+1; stream[i]=ra; i=i+1;                   // LDA #a
    stream[i]=8'h28; i=i+1; stream[i]=0; i=i+1; stream[i]=0; i=i+1; stream[i]=p; i=i+1; // PLP
    stream[i]=8'h4C; i=i+1; stream[i]=pc[7:0]; i=i+1; stream[i]=pc[15:8]; i=i+1;       // JMP pc
    ls = i;
  end endtask
  task build_ep; integer i; begin
    i = 0;
    ep[i]=8'h08; i=i+1; ep[i]=0; i=i+1; ep[i]=0; i=i+1;                         // PHP   (write: P)
    ep[i]=8'h8D; i=i+1; ep[i]=0; i=i+1; ep[i]=3; i=i+1; ep[i]=0; i=i+1;        // STA $0300
    ep[i]=8'h8E; i=i+1; ep[i]=1; i=i+1; ep[i]=3; i=i+1; ep[i]=0; i=i+1;        // STX $0301
    ep[i]=8'h8C; i=i+1; ep[i]=2; i=i+1; ep[i]=3; i=i+1; ep[i]=0; i=i+1;        // STY $0302
    ep[i]=8'hBA; i=i+1; ep[i]=0; i=i+1;                                         // TSX
    ep[i]=8'h8E; i=i+1; ep[i]=3; i=i+1; ep[i]=3; i=i+1; ep[i]=0; i=i+1;        // STX $0303
    le = i;
  end endtask
  task show(input integer msg_k); begin
    if (shown < 3) begin shown = shown + 1;
      $display("  test %0d (pc=%0h s=%0h a=%0h x=%0h y=%0h p=%0h): %0s", ntest, pc, s, ra, x, y, p, why);
    end end endtask
  initial begin
    if (!$value$plusargs("VEC=%s", vecf)) begin $display("FAIL no +VEC"); $finish; end
    fd = $fopen(vecf, "r"); if (fd == 0) begin $display("FAIL cannot open %0s", vecf); $finish; end
    for (k = 0; k < 65536; k = k + 1) begin mem[k] = 0; valid[k] = 0; end
    build_ep; do_reset;
    while (!$feof(fd)) begin
      r = $fscanf(fd, "%h %h %h %h %h %h %h %h %h %h %h %h %h %h", pc, s, ra, x, y, p, fpc, fs, fa, fx, fy, fp, nc, nr);
      if (r == 14) begin
        for (k = 0; k < nc; k = k + 1) r = $fscanf(fd, "%h %h %h", ca[k], cv[k], cr[k]);
        for (k = 0; k < nr; k = k + 1) r = $fscanf(fd, "%h %h", ua[k], uv[k]);
        ntest = ntest + 1; stray = 0; bad = 0; nt = 0; why = "";
        build_setup;
        for (k = 0; k < nr; k = k + 1) begin mem[ua[k]] = uv[k]; valid[ua[k]] = 1; touched[nt] = ua[k]; nt = nt + 1; end
        // setup: the cycle already on the bus (sync) gets stream[0]
        if (cyc_pending) begin cyc_pending = 0; d_in = stream[0]; k = 1; end else begin cyc(1, stream[0]); k = 1; end
        for (; k < ls; k = k + 1) cyc(1, stream[k]);
        // instruction under test
        for (c = 0; c < nc; c = c + 1) begin
          cyc(2, 0);
          if (a !== ca[c] || rw !== cr[c][0] || ((rw ? d_in : d_out) !== cv[c])) begin
            if (!bad) begin bad = 1; $sformat(why, "cycle %0d: got a=%0h d=%0h %0s, vector a=%0h d=%0h %0s", c, a, (rw ? d_in : d_out), rw ? "rd" : "wr", ca[c], cv[c], cr[c] ? "rd" : "wr"); end
          end
        end
        // epilogue: first cycle shows the next fetch, i.e. the final PC
        nwr = 0; gpc = -1;
        for (k = 0; k < le; k = k + 1) begin
          cyc(1, ep[k]);
          if (k == 0) gpc = a;
          if (!rw) begin wr_a[nwr] = d_out; nwr = nwr + 1; end
        end
        // epilogue's first cycle: the sample above was taken after d_in was set, but a is unchanged within the cycle
        gp = wr_a[0]; ga = wr_a[1]; gx = wr_a[2]; gy = wr_a[3]; gs = (wr_a[4] + 1) & 255;
        if (!bad && nwr != 5) begin bad = 1; why = "epilogue lost step (core cycle count differs from vector)"; end
        if (!bad && (gpc !== fpc || gs !== fs || ga !== fa || gx !== fx || gy !== fy || ((gp & 8'hCF) !== (fp & 8'hCF)))) begin
          bad = 1; $sformat(why, "final pc=%0h s=%0h a=%0h x=%0h y=%0h p=%0h, vector pc=%0h s=%0h a=%0h x=%0h y=%0h p=%0h", gpc, gs, ga, gx, gy, gp & 8'hCF, fpc, fs, fa, fx, fy, fp & 8'hCF);
        end
        if (!bad && stray != 0) begin bad = 1; why = "read an address the vector does not list"; end
        if (bad) begin nfail = nfail + 1; show(0); end
        for (k = 0; k < nt; k = k + 1) valid[touched[k]] = 0;
        if (bad) do_reset;
      end
    end
    $display("%0s tests=%0d failing=%0d", nfail == 0 && ntest > 0 ? "PASS" : "FAIL", ntest, nfail);
    $finish;
  end
endmodule
