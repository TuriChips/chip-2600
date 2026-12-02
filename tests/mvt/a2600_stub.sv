// =====================================================================================
// STUB, NOT THE 2600.  tests/mvt/a2600_stub.sv  (chip-2600#119)
// A tiny module with the spec 2.3 ports of `a2600`, only so scripts/run_mvt.sh can be built
// and dry-run before Zura's real a2600 lands.  It runs no CPU and no TIA.  It:
//   - fetches nothing from the cartridge (cart_a just counts, cart_d is ignored),
//   - writes $81..$83 = $01,$02,$03 and then $A5 to RAM $80 on its CPU-bus taps (a, d, rw),
//   - emits a made-up video signal: 262 lines of 228 colour clocks, VSYNC set mid-line 261 and
//     cleared in line 2 (3 VSYNC lines), then 259 visible lines whose 7-bit code is a fixed function of (x, y).  Not an MVT picture.
// Model clock: 2 `clk` per colour clock (spec D2).  syn is active HIGH here (see SYN_ACTIVE_HIGH
// in tests/mvt/mvt_main.cpp); VSYNC lines hold syn high for the whole line, HSYNC is CLK 20..36.
// =====================================================================================
module a2600 (
  input  wire        clk, rst,
  output wire [11:0] cart_a, input wire [7:0] cart_d,
  input  wire [7:0]  swcha_in, swchb_in, input wire [5:0] inpt,
  output reg         syn, blk, output reg [2:0] lum, output reg [3:0] col,
  output reg  [3:0]  aud0, aud1,
  output reg  [12:0] a, output reg [7:0] d, output reg rw);
  reg [8:0]  tick;          // model clocks (half colour clocks) in the line, 0..455
  reg [8:0]  line;          // 0..261
  reg [15:0] cyc;           // CPU-cycle-ish counter for the fake bus script
  assign cart_a = cyc[11:0];
  wire [7:0] cc = tick[8:1];                       // colour clock in the line, 0..227
  wire [7:0] x  = cc - 8'd68;
  wire vis = (line >= 9'd2) && (cc >= 8'd68);
  always @(posedge clk) begin
    if (rst) begin tick <= 0; line <= 0; cyc <= 0; syn <= 0; blk <= 1; lum <= 0; col <= 0;
                   aud0 <= 0; aud1 <= 0; a <= 13'h1000; d <= 0; rw <= 1;
    end else begin
      tick <= (tick == 9'd455) ? 9'd0 : tick + 9'd1;
      if (tick == 9'd455) line <= (line == 9'd261) ? 9'd0 : line + 9'd1;
      // VSYNC like a real ROM: set mid-line 261 (cc 87), held through lines 0,1, cleared at cc 10 of line 2.
      syn <= (line == 9'd261 && cc >= 8'd87) || line < 9'd2 || (line == 9'd2 && cc < 8'd10)
             || (cc >= 8'd20 && cc < 8'd36);
      blk <= !vis;
      {col, lum} <= vis ? {x[3:0] ^ line[3:0], x[6:4] ^ line[2:0]} : 7'd0;
      // fake bus script, one step per 6 model clocks (a CPU cycle): $81..$83 then $80 = $A5, held.
      cyc <= cyc + 16'd1;
      case (cyc / 6)
        16'd100: begin a <= 13'h0081; d <= 8'h01; rw <= 0; end
        16'd101: begin a <= 13'h0082; d <= 8'h02; rw <= 0; end
        16'd102: begin a <= 13'h0083; d <= 8'h03; rw <= 0; end
        16'd103: begin a <= 13'h0080; d <= 8'hA5; rw <= 0; end
        16'd104: begin a <= 13'h1000; d <= 8'h00; rw <= 1; end
        default: ;
      endcase
    end
  end
endmodule
