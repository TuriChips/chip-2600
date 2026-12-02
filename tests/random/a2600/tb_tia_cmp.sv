// tb_tia_cmp.sv (Beru, chip-2600#149): rtl `tia` alone, one stimulus line per model tick, outputs after the tick (tia_top bench convention:
// inputs change 1 ns after the posedge of their tick, outputs are sampled 3 ns after it; rst is applied just BEFORE the posedge that
// starts its tick, so a reset tick is the first reset-state tick, like the ref models).
// stim word (hex), packed {rst, sel, rw, a[5:0], d[7:0], inpt[5:0]};  sel = 1: cs = 4'b0010 (the selecting level), 0: cs = 0.
// out line (hex): phi0 d_out d_oe rdy syn blk lum col aud0 aud1.   phi2 is the tia's own phi0 (board wiring, spec 4.2 / D3).
// +STIM=file +OUT=file +N=ticks
`timescale 1ns/1ps
module tb_tia_cmp;
    reg clk = 0, rst = 0, rw = 1; reg [3:0] cs = 0; reg [5:0] a = 0; reg [7:0] d_in = 0; reg [5:0] inpt = 6'h3f;
    wire phi0, rdy, syn, blk; wire [1:0] d_out, d_oe; wire [2:0] lum; wire [3:0] col, aud0, aud1;
    tia dut (.clk(clk), .rst(rst), .phi0(phi0), .phi2(phi0), .cs(cs), .rw(rw), .a(a), .d_in(d_in), .d_out(d_out), .d_oe(d_oe), .rdy(rdy),
             .syn(syn), .blk(blk), .lum(lum), .col(col), .aud0(aud0), .aud1(aud1), .inpt(inpt));
    reg [31:0] mem [0:2097151];
    integer n, i, f; reg [1023:0] stimf, outf; reg [31:0] w;
    initial begin
        if (!$value$plusargs("STIM=%s", stimf) || !$value$plusargs("OUT=%s", outf) || !$value$plusargs("N=%d", n)) begin $display("need +STIM +OUT +N"); $finish; end
        $readmemh(stimf, mem); f = $fopen(outf, "w");
        for (i = 0; i < n; i = i + 1) begin
            w = mem[i];
            rst = w[22];
            #1 clk = 1;
            #1 cs = w[21] ? 4'b0010 : 4'b0000; rw = w[20]; a = w[19:14]; d_in = w[13:6]; inpt = w[5:0];
            #2;
            $fwrite(f, "%h %h %h %h %h %h %h %h %h %h\n", phi0, d_out, d_oe, rdy, syn, blk, lum, col, aud0, aud1);
            #2 clk = 0; #2;
        end
        $fclose(f); $finish;
    end
endmodule
