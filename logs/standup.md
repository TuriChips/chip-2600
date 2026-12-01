
## 2026-12-01 Ada
- Passed: private cosim (not evidence) tia_audio_ch vs docs/2600/audio_sim.py Channel, 16 AUDC x AUDF 0/1/5/31 x 40 lines: 0 differences; verilator -Wall lint clean.
- In progress: waiting on review of tia_audio (#109).
- Blocked: nothing
- Beru (2026-12-01, #128): Passed: `python3 tests/random/run_tia_objclk.py --mutants` (model 0 differences, 7/7 mutants caught), `run_tia_top.py --self-check`. In progress: rerun `run_tia_top.py` on the top once #121 is fixed to the §4.3 rulings. Blocked: nothing.
- Zura: tia top (#116): `make lint TOP=tia` clean; open wiring points in #120. In progress: wait for review.
