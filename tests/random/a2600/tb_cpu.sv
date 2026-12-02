// tb_cpu.sv (Beru, chip-2600#149): m6502 core alone, 8 KB memory (A12-A0), ce = 1, per-cycle bus trace for the CPU-model check.
// +MEM=file (8192 hex bytes) +RDY=file (one 0/1 per cycle) +OUT=file +N=cycles
`timescale 1ns/1ps
module tb_cpu;
    reg clk = 0, res_n = 0;
    reg rdy = 1;
    wire [15:0] a; wire [7:0] d_out; wire d_oe, rw, sync;
    reg [7:0] mem [0:8191];
    reg [7:0] rdyv [0:65535];
    wire [7:0] d_in = rw ? mem[a[12:0]] : 8'hxx;
    m6502 dut (.clk(clk), .ce(1'b1), .res_n(res_n), .a(a), .d_in(d_in), .d_out(d_out), .d_oe(d_oe), .rw(rw), .sync(sync),
               .rdy(rdy), .irq_n(1'b1), .nmi_n(1'b1), .so_n(1'b1));
    integer n, i, f; reg [1023:0] memf, rdyf, outf;
    initial begin
        if (!$value$plusargs("MEM=%s", memf) || !$value$plusargs("RDY=%s", rdyf) || !$value$plusargs("OUT=%s", outf) || !$value$plusargs("N=%d", n)) begin
            $display("need +MEM +RDY +OUT +N"); $finish; end
        $readmemh(memf, mem); $readmemh(rdyf, rdyv);
        f = $fopen(outf, "w");
        repeat (3) begin #5 clk = 1; #5 clk = 0; end
        res_n = 1;
        for (i = 0; i < n; i = i + 1) begin
            rdy = rdyv[i][0];
            #1;
            $fwrite(f, "%0d %h %0d %h\n", i, a, rw, rw ? 8'h00 : d_out);
            #4 clk = 1;
            if (!rw && !a[12]) mem[a[12:0]] <= d_out;
            #5 clk = 0;
        end
        $fclose(f); $finish;
    end
endmodule
