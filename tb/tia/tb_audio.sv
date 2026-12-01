// Testbench T10 (audio): tia_audio, ONE channel (the top instantiates it twice). Spec: docs/spec.md 6.10, 8.2 T10, 5 (audio reset Decision).
// Expected values come from the spec only: the closed-form equations of 6.10 "Feedback", its "Timing" and "After an RSYNC" rules, and the SPG p.43 mode
// periods it lists. Nothing is read from the RTL, ref/ or audio_sim.py. The checks below are an event model written here from those equations.
//
// Block under test: one channel, tia_audio_ch (Ada, #109; tia_audio = two of them). First line after rst has no AΦ1 (SHB = 0 after reset, Beru #110), so its CLK 4 pulse is not driven.
// Ports:
//   tia_audio_ch(clk, rst, aphi1, aphi2, audf[4:0], audc[3:0], audv[3:0], aud[3:0])
//   clk    one CLK colour clock per cycle (the spec's "CLK" index).  rst: synchronous, 1 = the section 5 state.
//   aphi1/aphi2  the audio clock levels from the HSync decode: aphi1 high for CLK 4..7 and 76..79 of the line, aphi2 for CLK 36..39 and 148..151
//                (spec: "high CLK 4-8", i.e. the pulse ends at the edge into CLK 8).  Driven by the testbench, also through RSYNC lines.
//   audf/audc/audv  the register outputs (static latches); a write in CPU cycle c changes them at the start of CLK 3c+3 (spec 4.2, 6.10).
//   aud    = AUDV when the shift counter's output bit s9 = 1, else 0, combinational on s9 and audv.
// Time convention: the testbench changes inputs at the falling edge that starts CLK n; the block's rising edge is in the middle of CLK n.
// "Visible from CLK n" means the value read just after that CLK's rising edge (the end of CLK n).  So the Q chain, which steps when the
// AΦ2 pulse ends (the falling edge of aphi2 is seen on the edge in CLK 40/152), shows aud from CLK 40/152, and one CLK earlier it must not.
// A register written during a pulse (cycle 3c+3 inside CLK 4..7, 76..79, 36..39, 148..151) is seen by that pulse's end-of-pulse samples (6.10).
// Not asserted: write cycle c = 11 (CLK 36, the AΦ2 rise) and RSYNC in c = 23, 47 (6.10 [check]); the runs skip them and say so.
// A failed check prints "FAIL ..."; the run ends with "PASS" or "FAIL: <n> of <m> checks".
`timescale 1ns/1ps
module tb_audio;
  logic clk = 0, rst = 0, aphi1 = 0, aphi2 = 0;
  logic [4:0] audf = 0; logic [3:0] audc = 0, audv = 0; wire [3:0] aud;
  tia_audio_ch dut (.clk(clk), .rst(rst), .aphi1(aphi1), .aphi2(aphi2), .audf(audf), .audc(audc), .audv(audv), .aud(aud));
  always #5 clk = ~clk;

  int errs = 0, nchk = 0;
  task automatic fail(input string m); errs++; $display("FAIL %s", m); endtask

  // ---------------- the model, from 6.10 ----------------
  // n[0..4] = n1..n5, s[0..3] = s6..s9. sn1/sn5/sen = the TΦ1 samples (next n1, n5, Q-step enable). x1 = match sampled in AΦ1, x2 = transferred in AΦ2.
  logic [4:0] n; logic [3:0] s; int v; logic x1, x2, sn1, sn5, sen;
  logic [4:0] mf; logic [3:0] mc, mv;   // registers as the testbench last wrote them
  function automatic logic fb_sel_t(); // t = s9 if C1 C0 = 00 else n3
    return (mc[1:0] == 2'b00) ? s[3] : n[2];
  endfunction
  task automatic m_sample();           // TΦ1: sample next n1, n5, and the Q-step enable, with C as it stands (6.10 Feedback)
    logic allz5, allz4;
    allz5 = (n == 5'b0); allz4 = (s == 4'b0);
    sn1 = (mc == 4'b0) | (n[4] ^ fb_sel_t()) | (allz5 & (mc[0] | mc[1] | allz4));
    sn5 = n[4];
    sen = ~mc[1] | (mc[1] & mc[0] & n[4]) | (mc[1] & ~mc[0] & (n[3:0] == 4'b1000)); // n1..n4 = 0001
  endtask
  function automatic logic m_p();      // NOT P: new s6, from the sampled n5, s as they were, C as it stands at the box clock
    if (mc == 4'b0) return 1'b1;
    case (mc[3:2])
      2'b00: return (s[2] ^ s[3]) | (s == 4'b0);
      2'b11: return ~s[2] | (s[0] & ~s[1]);
      2'b01: return ~s[0];
      default: return sn5;
    endcase
  endfunction
  task automatic m_reset();            // section 5: n, s, v, match latches 0; the TΦ1 samples are what a TΦ1 would sample now (registers 0)
    n = 0; s = 0; v = 0; x1 = 0; x2 = 0; m_sample();
  endtask
  logic m_step_done;                   // set when an AΦ2 end stepped the noise clock (a match)
  task automatic m_end(input int kind);  // the end of an AΦ1 (kind 1) or AΦ2 (kind 2) pulse
    m_step_done = 0;
    if (kind == 1) begin
      if (x2) m_sample();
      x1 = (v == {27'b0, mf});
    end else begin
      x2 = x1;
      if (x1) begin
        if (sen) s = {s[2:0], m_p()};      // s6 <- NOT P, s7 <- s6, ... (uses n5 sample, not the new n)
        n = {n[3:0], sn1};
        m_step_done = 1;
      end
      v = x1 ? 0 : ((v + 1) & 31);
    end
  endtask
  function automatic logic [3:0] m_aud(); return s[3] ? mv : 4'b0; endfunction

  // ---------------- scenario driver ----------------
  int ev_t [$], ev_k [$];   // pulse starts: CLK, kind 1/2
  int pe_t [$], pe_k [$];   // pulse ends
  int wq_t [$], wq_r [$], wq_v [$];  // register writes: CLK, 0 F / 1 C / 2 V, value
  int rs_l [$], rs_w [$];   // RSYNC: line index, write cycle
  int gorg, gl;
  int rst_t;                // optional mid-run reset at this CLK (2 CLK long), -1 none
  logic [31:0] hash;
  logic seqrec; logic seq [$];
  logic edgechk; int nedge_bad; int last_org_chk;
  int nbad; int first_bad; int npre = 0;

  task automatic wr(input int t, input int r, input int val); wq_t.push_back(t); wq_r.push_back(r); wq_v.push_back(val); endtask
  task automatic wrc(input int line, input int c, input int r, input int val); wr(line*228 + 3*c + 3, r, val); endtask
  // events of the next line: A-phi pulses at 4, 36, 76, 148, minus the ones an RSYNC in write cycle c cuts (6.10 After an RSYNC): the old pulse happens iff t - 4 <= 3c + 3
  task automatic gen_line();
    int c; int tt [4]; tt[0] = 4; tt[1] = 36; tt[2] = 76; tt[3] = 148;
    c = -1; for (int i = 0; i < rs_l.size(); i++) if (rs_l[i] == gl) c = rs_w[i];
    for (int i = 0; i < 4; i++)
      if ((gl == 0 && i == 0) ? 0 : (c < 0 || tt[i] - 4 <= 3*c + 3)) begin ev_t.push_back(gorg + tt[i]); ev_k.push_back((i % 2) + 1); end
    gorg += (c < 0) ? 228 : 3*c + 6;
    gl++;
  endtask

  task automatic run(input string name, input int ncyc, input bit plain);
    int T, a1u, a2u; logic [3:0] pa; logic [3:0] pm; logic [3:0] e; int org;
    nbad = 0; first_bad = -1; hash = 32'h811c9dc5; nedge_bad = 0;
    // reset
    rst = 1; aphi1 = 0; aphi2 = 0; audf = 0; audc = 0; audv = 0; mf = 0; mc = 0; mv = 0; m_reset();
    @(posedge clk); @(posedge clk); @(posedge clk);
    T = 0; a1u = 0; a2u = 0; pa = 0; pm = 0; org = 0;
    for (T = 0; T < ncyc; T++) begin
      @(negedge clk);
      if (T == 0) rst = 0;
      if (rst_t >= 0 && (T == rst_t || T == rst_t + 1)) begin
        rst = 1; audf = 0; audc = 0; audv = 0; mf = 0; mc = 0; mv = 0; m_reset();
      end else if (rst_t >= 0 && T == rst_t + 2) rst = 0;
      while (gorg < T + 400) gen_line();
      while (wq_t.size() > 0 && wq_t[0] <= T) begin
        if (wq_t[0] == T) begin
          case (wq_r[0])
            0: begin audf = 5'(wq_v[0]); mf = 5'(wq_v[0]); end
            1: begin audc = 4'(wq_v[0]); mc = 4'(wq_v[0]); end
            default: begin audv = 4'(wq_v[0]); mv = 4'(wq_v[0]); end
          endcase
        end
        void'(wq_t.pop_front()); void'(wq_r.pop_front()); void'(wq_v.pop_front());
      end
      while (ev_t.size() > 0 && ev_t[0] == T) begin
        if (ev_k[0] == 1) a1u = T + 4; else a2u = T + 4;
        pe_t.push_back(T + 4); pe_k.push_back(ev_k[0]);
        void'(ev_t.pop_front()); void'(ev_k.pop_front());
      end
      aphi1 = (T < a1u); aphi2 = (T < a2u);
      m_step_done = 0;
      while (pe_t.size() > 0 && pe_t[0] == T) begin m_end(pe_k[0]); void'(pe_t.pop_front()); void'(pe_k.pop_front()); end
      #1; if (!rst && aud !== m_aud()) begin npre++; if (npre <= 3) $display("  PRE %s: CLK %0d (CLK %0d of line): aud = %0h, expected %0h", name, T, T%228, aud, m_aud()); end
      @(posedge clk); #1;
      e = m_aud();
      hash = (hash ^ {28'b0, e}) * 32'h01000193;
      if (aud !== e) begin nbad++; if (first_bad < 0) first_bad = T; if (nbad <= 3) $display("  %s: CLK %0d (line %0d, CLK %0d of it): aud = %0h, expected %0h", name, T, T/228, T%228, aud, e); end
      if (seqrec && m_step_done) seq.push_back(aud != 0);
      if (plain && edgechk && T > 0 && mv == pm && aud !== pa && (T % 228) != 40 && (T % 228) != 152) nedge_bad++;
      pa = aud; pm = mv;
    end
    nchk++;
    if (nbad != 0) fail($sformatf("%s: %0d of %0d CLK differ from the spec model, first at CLK %0d", name, nbad, ncyc, first_bad));
    if (plain && edgechk && nedge_bad != 0) fail($sformatf("%s: output changed at %0d CLK other than CLK 40/152 of a line", name, nedge_bad));
  endtask

  task automatic clear_sched(); ev_t.delete(); ev_k.delete(); pe_t.delete(); pe_k.delete(); wq_t.delete(); wq_r.delete(); wq_v.delete(); rs_l.delete(); rs_w.delete(); gorg = 0; gl = 0; rst_t = -1; endtask

  // ---------------- SPG p.43 periods (6.10 closure) ----------------
  function automatic int spg_period(input int code);
    case (code)
      0, 11: return 1;  1: return 15;  2, 3: return 465;  4, 5: return 2;  6, 10: return 31;  7: return 31;
      8: return 511;  9: return 31;  12, 13: return 6;  default: return 93;  // 14, 15
    endcase
  endfunction
  function automatic bit periodic(input int lo, input int len, input int p);
    for (int i = lo; i + p < lo + len; i++) if (seq[i] !== seq[i + p]) return 0;
    return 1;
  endfunction

  function automatic bit has(input string ch);
    for (int i = 0; i < only.len(); i++) if (only[i] == ch[0]) return 1;
    return 0;
  endfunction
  string only;
  int total_runs = 0;
  initial begin
    int P, steps, nl, lines, F, w, cc, c0v, c1v, cnew, cold, fo, fn, line_w, wl, fv;
    int cs [12]; int rnd; int bad1;
    cs[0]=0; cs[1]=1; cs[2]=2; cs[3]=12; cs[4]=13; cs[5]=22; cs[6]=23; cs[7]=24; cs[8]=25; cs[9]=26; cs[10]=48; cs[11]=49;
    seqrec = 0; edgechk = 1; clear_sched();
    if (!$value$plusargs("only=%s", only)) only = "ABCDEF";
    @(negedge clk);

    // ===== A: all 16 AUDC x AUDF 0/1/31, 2 poly periods (+ the 62-step lead-in) from rst; write cycle 0 of the first line =====
    if (has("A")) begin
    $display("== A: 16 AUDC x AUDF 0/1/31 from rst");
    for (int code = 0; code < 16; code++) for (int fi = 0; fi < 3; fi++) begin
      F = (fi == 0) ? 0 : (fi == 1) ? 1 : 31;
      P = spg_period(code); steps = 2*P + 64;
      nl = (steps * (F + 1) + 1) / 2 + 20;  // +20: after rst the first AΦ2 has no AΦ1, v runs ahead, and F = 0/1 first matches after the wrap (~17 lines, Beru)
      clear_sched(); wrc(0, 0, 0, F); wrc(0, 0, 1, code); wrc(0, 0, 2, 11);
      seqrec = 1; seq.delete();
      run($sformatf("A AUDC=%0d AUDF=%0d", code, F), nl * 228, 1);
      seqrec = 0;
      // the spec's mode: period of the output bit stream (one sample per noise-clock step), after the lead-in
      nchk++;
      if (seq.size() < steps) fail($sformatf("A AUDC=%0d AUDF=%0d: %0d noise-clock steps seen, expected at least %0d", code, F, seq.size(), steps));
      else begin
        if (!periodic(64, 2*P, P)) fail($sformatf("A AUDC=%0d AUDF=%0d: output is not periodic with the SPG p.43 period %0d", code, F, P));
        else for (int d = 1; d < P; d++) if (P % d == 0 && periodic(64, 2*P, d)) fail($sformatf("A AUDC=%0d AUDF=%0d: output period is %0d, SPG p.43 says %0d", code, F, d, P));
        if (code == 0 || code == 11) begin bad1 = 0; for (int i = 64; i < steps; i++) if (seq[i] !== 1'b1) bad1++; if (bad1 != 0) fail($sformatf("A AUDC=%0d AUDF=%0d: output not constant 1 in %0d steps after the lead-in", code, F, bad1)); end
      end
      if (F == 0 || code == 0) $display("   hash A code %0d F %0d: %08h", code, F, hash);
      total_runs++;
    end

    end
    // ===== B: AUDF lowered below the running count (wraps through 31), and raised =====
    if (has("B")) begin
    $display("== B: AUDF changed under a running divider");
    for (int code = 0; code < 16; code++) for (int k = 0; k < 6; k++) for (int j = 0; j < 3; j++) begin
      case (k) 0: begin fo = 31; fn = 0; end 1: begin fo = 31; fn = 3; end 2: begin fo = 16; fn = 0; end
               3: begin fo = 16; fn = 3; end 4: begin fo = 3; fn = 31; end default: begin fo = 0; fn = 31; end endcase
      clear_sched(); wrc(0, 0, 0, fo); wrc(0, 0, 1, code); wrc(0, 0, 2, 15);
      case (j) 0: wrc(5, 10, 0, fn); 1: wrc(6, 40, 0, fn); default: wrc(8, 1, 0, fn); endcase
      run($sformatf("B AUDC=%0d AUDF %0d->%0d (%0d)", code, fo, fn, j), 45 * 228, 0);
      total_runs++;
    end

    end
    // ===== C: register writes between and inside AΦ1 / AΦ2 (c = 1, 12, 25, 49 land inside; 0, 2, 13, 24, 26, 48, 50 around them). c = 11 is [check]: not asserted =====
    if (has("C")) begin
    $display("== C: writes around and inside the pulses (c = 11 skipped, [check])");
    for (int ci = 0; ci < 12; ci++) begin
      cc = cs[ci];
      for (int fi = 0; fi < 2; fi++) for (int cold = 0; cold < 16; cold++) for (int cnew = 0; cnew < 16; cnew++) begin
        F = fi;
        clear_sched(); wrc(0, 0, 0, F); wrc(0, 0, 1, cold); wrc(0, 0, 2, 9); wrc(3, cc, 1, cnew);
        run($sformatf("C AUDC %0d->%0d at c=%0d, AUDF=%0d", cold, cnew, cc, F), 8 * 228, 0);
        total_runs++;
      end
      for (int code = 0; code < 16; code++) for (int k = 0; k < 6; k++) begin
        case (k) 0: begin fo = 0; fn = 1; end 1: begin fo = 1; fn = 0; end 2: begin fo = 0; fn = 31; end
                 3: begin fo = 31; fn = 0; end 4: begin fo = 1; fn = 31; end default: begin fo = 0; fn = 2; end endcase
        clear_sched(); wrc(0, 0, 0, fo); wrc(0, 0, 1, code); wrc(0, 0, 2, 9); wrc(3, cc, 0, fn);
        run($sformatf("C AUDC=%0d AUDF %0d->%0d at c=%0d", code, fo, fn, cc), 8 * 228, 0);
        total_runs++;
      end
      // AUDF from 31 to the value the divider holds when the pulse samples it (v counts one per AΦ2): the write is a hit only if the sample sees the new value
      for (int code = 0; code < 16; code++) for (int d = 0; d < 4; d++) begin
        wl = 3; fv = 2*wl + d;
        clear_sched(); wrc(0, 0, 0, 31); wrc(0, 0, 1, code); wrc(0, 0, 2, 9); wrc(wl, cc, 0, fv);
        run($sformatf("C AUDC=%0d AUDF 31->%0d at c=%0d line %0d", code, fv, cc, wl), 10 * 228, 0);
        total_runs++;
      end
    end

    end
    // ===== D: AUDV takes effect at once (no clock needed): random volumes written in every write cycle =====
    if (has("D")) begin
    $display("== D: AUDV at once");
    rnd = 32'h1234567;
    for (int code = 0; code < 16; code++) for (int fi = 0; fi < 2; fi++) begin
      clear_sched(); wrc(0, 0, 0, fi); wrc(0, 0, 1, code);
      for (int c = 1; c < 76*12; c++) begin rnd = rnd * 1103515245 + 12345; wrc(0, c, 2, (rnd >> 16) & 15); end
      run($sformatf("D AUDC=%0d AUDF=%0d AUDV random per cycle", code, fi), 12 * 228, 0);
      total_runs++;
    end

    end
    // ===== E: RSYNC in every write cycle (c = 23, 47 are [check]: skipped), every AUDC, AUDF 0/1/31 =====
    if (has("E")) begin
    $display("== E: RSYNC in write cycles 0..75 (c = 23, 47 skipped, [check])");
    for (int c = 0; c < 76; c++) begin
      if (c == 23 || c == 47) $display("   c = %0d: SKIPPED ([check] in 6.10)", c);
      else for (int code = 0; code < 16; code++) for (int fi = 0; fi < 3; fi++) begin
        F = (fi == 0) ? 0 : (fi == 1) ? 1 : 31;
        w = (F == 31) ? 14 + (c % 3) : 3 + (c % 3);
        clear_sched(); wrc(0, 0, 0, F); wrc(0, 0, 1, code); wrc(0, 0, 2, 13); rs_l.push_back(w); rs_w.push_back(c);
        run($sformatf("E RSYNC c=%0d AUDC=%0d AUDF=%0d (line %0d)", c, code, F, w), (w + ((F == 31) ? 22 : 6)) * 228, 0);
        total_runs++;
      end
    end

    end
    // ===== F: reset in the middle of a run returns to the section 5 state =====
    if (has("F")) begin
    $display("== F: rst mid-run");
    for (int code = 0; code < 16; code++) for (int fi = 0; fi < 2; fi++) begin
      clear_sched(); wrc(0, 0, 0, fi); wrc(0, 0, 1, code); wrc(0, 0, 2, 15);
      rst_t = 4 * 228 + 100;
      wr(rst_t + 3, 0, fi); wr(rst_t + 3, 1, code); wr(rst_t + 3, 2, 15);
      run($sformatf("F rst AUDC=%0d AUDF=%0d", code, fi), 14 * 228, 0);
      total_runs++;
    end

    end
    $display("%0d scenario runs", total_runs);
    nchk++;
    if (npre) fail($sformatf("pre-edge: %0d CLK", npre));
    if (errs == 0) $display("PASS"); else $display("FAIL: %0d of %0d checks", errs, nchk);
    $finish;
  end
endmodule
