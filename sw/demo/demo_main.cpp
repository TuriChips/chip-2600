// Verilator driver: runs one 4 KB ROM on TOP=a2600 and dumps one record per colour clock.  chip-2600#179.
// Usage: demo_sim <rom.bin> <out.raw> <colour_clocks>
// Record (4 bytes): syn, blk, (col<<3)|lum, aud0 | aud1<<4.  Same clocking and cart wiring as tests/mvt/mvt_main.cpp
// (2 model clocks per colour clock, cart_d = rom[cart_a & 0xFFF], idle inputs). Analysis is in sw/demo/analyze.py.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include "Va2600.h"
#include "verilated.h"
static Va2600* top; static uint8_t rom[4096];
static void tick() {
  top->clk = 1; top->eval();
  top->cart_d = rom[top->cart_a & 0xFFF];
  top->eval(); top->clk = 0; top->eval();
}
int main(int argc, char** argv) {
  if (argc < 4) { fprintf(stderr, "usage: demo_sim rom.bin out.raw colour_clocks\n"); return 2; }
  FILE* f = fopen(argv[1], "rb"); if (!f) { perror(argv[1]); return 2; }
  memset(rom, 0xFF, sizeof rom); size_t n = fread(rom, 1, sizeof rom, f); fclose(f);
  if (n != 4096) { fprintf(stderr, "expected 4096 bytes, got %zu\n", n); return 2; }
  long ncc = atol(argv[3]);
  top = new Va2600;
  top->swcha_in = 0xFF; top->inpt = 0x3F; top->swchb_in = 0x0B; top->rst = 1;
  for (int i = 0; i < 16; i++) tick();
  top->rst = 0;
  FILE* o = fopen(argv[2], "wb");
  for (long c = 0; c < ncc; c++) {
    tick(); tick();
    uint8_t r[4] = { (uint8_t)top->syn, (uint8_t)top->blk, (uint8_t)(((top->col << 3) | top->lum) & 0x7F), (uint8_t)((top->aud0 & 15) | (top->aud1 << 4)) };
    fwrite(r, 1, 4, o);
  }
  fclose(o); printf("wrote %ld colour clocks\n", ncc); return 0;
}
