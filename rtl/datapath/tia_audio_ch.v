// TIA audio (spec 6.10, LD s4), two identical channels.  Owner: Ada.
//
// tia_audio_ch  one channel (this file).  tia_audio.v = two of them, ports named as tia_regs (audc0/1 audf0/1 audv0/1).
// Model of docs/2600/audio_sim.py `Channel` (turichips), spec 6.10 "Timing".  No clock of its own: the A-phi pulses are LEVELS from
// tia_htime (aphi1 high CLK 4-8 and 76-80, aphi2 high CLK 36-40 and 148-152).  Works at any tick width (one tick per CLK, or per
// half CLK as tia_htime): every action is tied to a level or to an edge of aphi2, never to a tick count.
//
// Ports (tia_audio_ch)
//   clk, rst   in 1   model clock; synchronous reset to the spec 5 state (n1..n5 = 0, s6..s9 = 0, v = 0, match latches = 0,
//                     T-phi1 samples = what a T-phi1 would sample from that state)
//   aphi1      in 1   A-phi1 level
//   aphi2      in 1   A-phi2 level
//   audc       in 4   AUDC D3..D0 (static latch, read all the time)
//   audf       in 5   AUDF D4..D0
//   audv       in 4   AUDV D3..D0
//   aud        out 4  audN = V when s9 = 1 else 0 (spec 6.10 Output).  Follows s9 and V at once; s9 changes in the tick where aphi2
//                     is first seen low (the CLK 40/152 tick), combinationally, so the pin is exact to the tick.
//   dbg_n 5, dbg_s 4, dbg_v 5   n1..n5 (bit0 = n1), s6..s9 (bit0 = s6), divider v, for the testbench.  Registered: they lag the
//                     pin by one tick, and dbg_n/dbg_v change one tick after aphi2 first reads 1.
//
// Behaviour
//  * A-phi1 (transparent while high, so it holds what was present at the END of the pulse: a write inside the pulse is seen):
//      Y <= (v == F);  if Z (previous pair matched): re-sample n_in = next five-bit chain value, N5 = ~n5, qs = (G2 == 0).
//    A doubled/stretched A-phi1 only re-samples (6.10 "After an RSYNC").
//  * A-phi2 rising edge: Z <= Y; v <= Y ? 0 : v + 1 (reset, not reload); if Y: n <= n_in.
//  * A-phi2 falling edge (E rises at the end of T-phi2): if Z && qs: s6..s9 <= {~P, s6, s7, s8}, P from the sampled N5, s as it stands
//    and AUDC as it stands.
//  * c = 11 (write Phi2 fall at the A-phi2 rise) is [check] in the spec; here the register value present before the edge is used.
`default_nettype none
module tia_audio_ch (
    input  wire       clk,
    input  wire       rst,
    input  wire       aphi1,
    input  wire       aphi2,
    input  wire [3:0] audc,
    input  wire [4:0] audf,
    input  wire [3:0] audv,
    output wire [3:0] aud,
    output wire [4:0] dbg_n,
    output wire [3:0] dbg_s,
    output wire [4:0] dbg_v
);
    reg [4:0] n;        // n1..n5, bit0 = n1
    reg [3:0] s;        // s6..s9, bit0 = s6
    reg [4:0] v;        // frequency divider counter
    reg       y;        // match sampled in A-phi1
    reg       z;        // match transferred in A-phi2
    reg [4:0] n_in;     // T-phi1 sample: next n1..n5
    reg       n5s;      // T-phi1 sample: N5 = NOT n5
    reg       qs;       // T-phi1 sample of the Q-step enable (G2 = 0)
    reg       a2d;      // aphi2 one tick ago

    // ---- AUDC decode (audio_sim.py nets()) ----
    wire a = audc[0], b = audc[1], u2 = audc[2], u3 = audc[3];

    // N5 as the gate network sees it: the live NOT n5 for the T-phi1 sample, the sampled one for the Q step
    wire [4:0] nn = n;
    wire       uw1 = ~(s[0] | s[1] | s[2] | s[3]);
    wire       uw2 = ~(~s[0] | s[1] | ~s[2]);
    wire       gf  = ~(uw1 | ~(~s[2] | s[3]) | (~s[2] & s[3]));
    wire       gd  = ~(uw2 | ~s[2]);

    // five-bit side
    wire up1 = ~(nn[0] | nn[1] | nn[2] | ~nn[3] | a | ~b);
    wire g1  = ~(~nn[4] | ~a | ~b);
    wire g2  = ~(g1 | ~b | up1);
    wire g3  = ~(a | b | uw1);
    wire up2 = ~(nn[0] | nn[1] | nn[2] | nn[3] | nn[4] | g3);
    wire m2  = ~(a | b);
    wire m   = ~(~(~nn[2] | m2) | (m2 & s[3]));
    wire c1  = ~(a | b | u2 | u3);
    wire g0  = ~(c1 | ~(nn[4] | m) | (nn[4] & m) | up2);
    wire n1n = ~g0;

    // Q-chain feed P with N5 = n5s (sampled)
    wire c2 = ~(u2 | u3 | gf);
    wire c3 = ~(~u2 | ~u3 | gd);
    wire c4 = ~(~u2 | u3 | s[0]);
    wire c5 = ~(u2 | ~u3 | n5s);
    wire p  = ~(c1 | c2 | c3 | c4 | c5);

    wire [3:0] s_next = {s[2:0], ~p};

    // ---- A-phi2 edges ----
    wire rise = aphi2 & ~a2d;
    wire fall = ~aphi2 & a2d;
    wire qstep = fall & z & qs;

    always @(posedge clk) begin
        a2d <= aphi2;
        if (rst) begin
            n <= 5'b0; s <= 4'b0; v <= 5'b0; y <= 1'b0; z <= 1'b0;
            n_in <= 5'b00001; n5s <= 1'b1; qs <= 1'b1;   // T-phi1 sample of the all-zero state with AUDC = 0
            a2d <= 1'b0;
        end else begin
            if (aphi1) begin
                y <= (v == audf);
                if (z) begin
                    n_in <= {n[3:0], n1n};
                    n5s  <= ~n[4];
                    qs   <= ~g2;
                end
            end
            if (rise) begin
                z <= y;
                v <= y ? 5'd0 : v + 5'd1;
                if (y) n <= n_in;
            end
            if (qstep) s <= s_next;
        end
    end

    wire s9 = qstep ? s_next[3] : s[3];
    assign aud   = s9 ? audv : 4'd0;
    assign dbg_n = n;
    assign dbg_s = s;
    assign dbg_v = v;
endmodule
`default_nettype wire
