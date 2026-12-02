// Verilator harness for TOP=a2600 (spec 2.3) running one MVT ROM.  chip-2600#119.
// Usage: mvt_sim selftest <rom.a26> [budget_frames]     -> prints "VERDICT ..." lines
//        mvt_sim shot     <rom.a26> <out.codes>         -> writes the captured frame, prints "FRAME ..."
// Never edited to fit a result: the constants below are the runner's whole policy.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <vector>
#include "Va2600.h"
#include "verilated.h"

// ---- policy constants -------------------------------------------------------------------------
static const int  MODEL_CLK_PER_CC     = 2;   // spec D2: one model clock per half OSC period. [check vs Zura's a2600]
static const int  CC_PER_LINE          = 228; // spec 4.1
static const int  HBLANK_CC            = 68;  // first visible pixel = colour clock 68 (spec 4.1)
static const int  HSYNC_START_CC       = 20;  // HSYNC rises at CLK 20 (spec 4.1 table), used to lock the line phase
static const int  HSYNC_MAX_PULSE_CC = 24; // a syn pulse up to this long is HSYNC (16 cc nominal, spec 4.1); longer is VSYNC
static const int  VISIBLE_PIXELS       = 160;
static const bool SYN_ACTIVE_HIGH      = true;// polarity of `syn` is [check: LD s1 C8] (spec 6.2); flip here if Zura's differs
static const int  VSYNC_MIN_SYN_CC     = CC_PER_LINE / 2; // a line is VSYNC if syn is asserted for more than half of it
// Frame rule (docs/mvt-report.md section 4), read from the pinned missingno source
//   crates/systems/vcs/tests/accuracy/common/mod.rs:116-122 (8 x step_frame, keep the last Some) and :34 (FRAME_LINE_BUDGET).
static const int  FRAME_NUMBER         = 8;   // step 8 frames, keep the last one produced
static const int  FRAME_LINE_BUDGET    = 400; // lines allowed per step_frame call (missingno mod.rs:34)
static const int  FRAME_MAX_LINES      = 400; // storage cap per frame
// Self-test: RESULT block at RAM $80..$83 (MVT include/result.h), mirrors per spec 8.1.
static const int  DEFAULT_BUDGET_FRAMES= 600; // frames of 262 lines; unmeasured, to be tuned from the first real run
static const int  LINES_PER_FRAME      = 262;
static const int  BUS_STABLE_SAMPLES   = 2;   // (a,d,rw=0) must hold this many consecutive model clocks to count as a write
static const int  DETAIL_GRACE_LINES   = 3;   // after the verdict keep running so $81..$83 writes land
static const uint8_t PASS_MAGIC = 0xA5, FAIL_MAGIC = 0x5A;
// -------------------------------------------------------------------------------------------------

static Va2600* top;
static uint8_t rom[4096];
static void tick() {
  top->clk = 1; top->eval();
  top->cart_d = rom[top->cart_a & 0xFFF];          // 4 KB image, cart_a = A0..A11 (spec 8.1)
  top->eval(); top->clk = 0; top->eval();
}
static void idle_inputs() { top->swcha_in = 0xFF; top->inpt = 0x3F; top->swchb_in = 0x0B; } // spec 8.1: inpt[5:0] = 1
static void reset_and_start() {
  idle_inputs(); top->rst = 1; for (int i = 0; i < 16; i++) tick(); top->rst = 0;
}
static bool ram_result_offset(unsigned a, int* off) { // A12=0, A7=1, A9=0: RIOT RAM; low 7 bits select the byte (spec 8.1)
  if ((a & 0x1000) || !(a & 0x80) || (a & 0x200)) return false;
  *off = a & 0x7F; return true;
}

// Colour-clock stepper: calls on_line(line_vsync, codes[160]) at each line end.
struct Video {
  int cc = 0; bool prev_syn = false; int syn_cc = 0; int pulse = 0; int sub = 0; bool locked = false;
  uint8_t line[VISIBLE_PIXELS];
  template <class F> void sample(F on_line) {
    if (++sub < MODEL_CLK_PER_CC) return; sub = 0;
    bool s = top->syn == (SYN_ACTIVE_HIGH ? 1 : 0);
    if (cc >= HBLANK_CC && cc < HBLANK_CC + VISIBLE_PIXELS) line[cc - HBLANK_CC] = top->blk ? 0 : ((top->col << 3) | top->lum) & 0x7F;
    if (s) syn_cc++;
    // HSYNC is a 16 cc pulse (spec 4.1). Lock the line phase on its FALLING edge, and only if the pulse was
    // that short: a VSYNC rising edge mid-line (or a held VSYNC) is a long pulse and must not re-lock (chip-2600#182).
    if (s) pulse++;
    else {
      if (prev_syn && pulse <= HSYNC_MAX_PULSE_CC) cc = HSYNC_START_CC + pulse; // RSYNC or a skewed line: re-lock
      pulse = 0;
    }
    prev_syn = s;
    if (++cc == CC_PER_LINE) { on_line(syn_cc > VSYNC_MIN_SYN_CC, line); cc = 0; syn_cc = 0; memset(line, 0, sizeof line); }
  }
};

int main(int argc, char** argv) {
  if (argc < 3) { fprintf(stderr, "usage: mvt_sim selftest|shot rom [budget_frames|out.codes]\n"); return 2; }
  const char* mode = argv[1];
  FILE* f = fopen(argv[2], "rb"); if (!f) { perror(argv[2]); return 2; }
  memset(rom, 0xFF, sizeof rom); size_t n = fread(rom, 1, sizeof rom, f); fclose(f);
  if (n != 4096) { fprintf(stderr, "%s: expected a 4096-byte image, got %zu\n", argv[2], n); return 2; }
  Verilated::commandArgs(argc, argv);
  top = new Va2600; reset_and_start();
  Video v;

  if (!strcmp(mode, "selftest")) {
    long budget_frames = argc > 3 ? atol(argv[3]) : DEFAULT_BUDGET_FRAMES;
    long budget_ticks = budget_frames * LINES_PER_FRAME * CC_PER_LINE * MODEL_CLK_PER_CC;
    uint8_t ram[4] = {0, 0, 0, 0}; int verdict = -1; long verdict_tick = 0; int grace = -1;
    int sa = -1; int sd = 0, run = 0;
    long t = 0;
    for (; t < budget_ticks; t++) {
      tick();
      unsigned a = top->a; int off;
      if (!top->rw && ram_result_offset(a, &off) && off < 4) {
        if (a == (unsigned)sa && top->d == sd) run++; else { sa = a; sd = top->d; run = 1; }
        if (run == BUS_STABLE_SAMPLES) {
          ram[off] = top->d;
          if (off == 0 && verdict < 0 && (top->d == PASS_MAGIC || top->d == FAIL_MAGIC)) { verdict = top->d; verdict_tick = t; grace = DETAIL_GRACE_LINES; }
        }
      } else run = 0;
      if (verdict >= 0) { v.sample([&](bool, const uint8_t*) { grace--; }); if (grace < 0) break; }
    }
    double frames = (double)(verdict >= 0 ? verdict_tick : t) / (LINES_PER_FRAME * CC_PER_LINE * MODEL_CLK_PER_CC);
    if (verdict == PASS_MAGIC) printf("VERDICT PASS frames=%.1f budget=%ld\n", frames, budget_frames);
    else if (verdict == FAIL_MAGIC) printf("VERDICT FAIL frames=%.1f budget=%ld code=$%02X observed=$%02X expected=$%02X\n", frames, budget_frames, ram[1], ram[2], ram[3]);
    else printf("VERDICT NONE frames=%.1f budget=%ld (no $A5/$5A written to $80 within the budget)\n", frames, budget_frames);
    return 0;
  }

  if (!strcmp(mode, "shot") && argc > 3) {
    // missingno run_screenshot: FRAME_NUMBER calls, each runs up to FRAME_LINE_BUDGET lines and returns a frame if one completed.
    std::vector<uint8_t> cur, kept; int cur_lines = 0, kept_lines = -1; bool in_vsync = true;
    long total_lines = 0; int calls_done = 0, lines_this_call = 0; bool got = false;
    // Frame = run of non-VSYNC lines; completes when the next VSYNC block starts (docs/mvt-report.md rule 2).
    auto on_line = [&](bool vs, const uint8_t* codes) {
      total_lines++; lines_this_call++;
      if (vs) { if (!in_vsync && cur_lines > 0) { kept = cur; kept_lines = cur_lines; got = true; } if (!in_vsync) { cur.clear(); cur_lines = 0; } in_vsync = true; }
      else { in_vsync = false; if (cur_lines < FRAME_MAX_LINES) { cur.insert(cur.end(), codes, codes + VISIBLE_PIXELS); cur_lines++; } }
    };
    long long guard = (long long)FRAME_NUMBER * FRAME_LINE_BUDGET * CC_PER_LINE * MODEL_CLK_PER_CC;
    bool call_got = false; int last_good = -1; std::vector<uint8_t> last_frame; int frames_seen = 0;
    for (long long t = 0; t < guard && calls_done < FRAME_NUMBER; t++) {
      tick();
      got = false;
      v.sample(on_line);
      if (got) { call_got = true; last_frame = kept; last_good = kept_lines; frames_seen++; }
      if (call_got || lines_this_call >= FRAME_LINE_BUDGET) { calls_done++; lines_this_call = 0; call_got = false; }
    }
    if (last_good < 0) { printf("FRAME NONE (no frame completed in %d x %d lines)\n", FRAME_NUMBER, FRAME_LINE_BUDGET); return 0; }
    FILE* o = fopen(argv[3], "wb"); fwrite(last_frame.data(), 1, last_frame.size(), o); fclose(o);
    printf("FRAME OK lines=%d width=%d frame_number=%d frames_seen=%d\n", last_good, VISIBLE_PIXELS, FRAME_NUMBER, frames_seen);
    return 0;
  }
  fprintf(stderr, "bad mode\n"); return 2;
}
