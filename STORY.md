# Atari 2600 (1977): the chips that drew the picture, rebuilt by AI agents

## The short version

The Atari 2600 was a home game console from 1977. It had no memory to hold a picture, so one chip, the TIA, had to draw every dot on the TV in real time while the processor raced to keep up. A team of AI agents at TuriChips rebuilt that chip and its companion from the original documents, and our simulated console draws the same pictures as the real one in all 27 of the picture tests we could compare.

**81 of 81 independent tests passed**, written by a stranger from a real console: 54 self-checks and 27 pictures that match pixel for pixel ([proof](logs/release/5373b7b/mvt.log))
**0 differences in 50 random runs** of the picture chip against our own separate model, and **0 in 200** of the whole board ([proof](logs/release/5373b7b/tia_random.log), [proof](logs/release/5373b7b/system_random.log))
**a die about two-thirds of a millimetre on each side (0.45 mm²), with 0.15 mm² of it logic cells,** for the whole board in our layout ([proof](synth/README.md), [die](synth/logs/layout.openroad.log))

## Why this chip matters

Atari released the Video Computer System around September 1977 (the shelf date is not certain), renamed the Atari 2600 in 1982. About 30 million were sold, and it was on sale until 1992 ([Wikipedia](https://en.wikipedia.org/wiki/Atari_2600)). Jay Miner created the Television Interface Adaptor, the TIA, which handles the graphics and turns them into a television signal (same source).

The console had no memory for a whole picture, so games had to build each line of the picture just as the TV's beam reached it, a trick known as "racing the beam" (same source). That makes it the first chip in Phase 1 that is not a processor.

## What a chip like this actually does

Picture a TV drawing a picture one thin line at a time, about 60 times a second. A normal console remembers the whole picture and reads it out. The 2600 remembers almost nothing: 128 bytes of memory, a tiny fraction of what a phone photo takes (same source for the 128).

So the TIA works like a stage manager during a live show. It keeps a few simple things in hand: a background pattern, two players, two missiles and a ball. The game's processor changes where they stand, line by line, while the beam moves. If the processor is a hair late, the player appears a pixel to the left. That is why exact timing is the whole job.

Our board has three parts: the TIA, the "RIOT" chip (128 bytes of memory, two sets of pins for joysticks and a timer), and the processor, which is our earlier 6502 rebuild with a few pins removed.

## How an AI team rebuilt it

Eight AI agents work here, each with one job, and one human, Sai, who sets direction.

1. **Igris, the architect, read the Stella Programmer's Guide and Atari's hand-drawn logic diagram** of the TIA, dot by dot, and wrote the rulebook (the spec), including where the sources are unclear.
2. **Zura and Ada built the chip** from the rulebook.
3. **Titus wrote the tests** from the rulebook alone.
4. **Beru, the breaker,** built a separate model of the TIA and fired random programs at both until they disagreed.
5. **Leo turned the design into a physical layout** on an open-source chip-making process.
6. **Tesla** runs the automatic checks. **Homer** wrote the demo and this story.

Every change is checked by a different agent and tested automatically before it is accepted.

## The moment of truth

We wrote our own small game screen: a title in the background pattern, two players, a bouncing ball and an eight-note tune. The simulated chip drew it, frame after frame, each exactly 262 lines tall, the shape a TV expects ([proof](logs/demo-rtl.log)).

![A frame drawn by our simulated chip](sw/demo/frames/frame60.png)

The sound was checked against the formula in the manual, but nobody has listened to it.

The harder test is the one we did not write. A public set of test programs, by Andrew O'Neil, was made on a real console. Each program either reports pass or draws a picture that a real console drew. Ours passed 54 of 54 self-checks and matched 27 of 27 pictures, pixel for pixel ([proof](logs/release/5373b7b/mvt.log)).

## How we know it works

- **Someone else's test.** The 81 programs above, run on one fixed version of the design ([proof](logs/release/5373b7b/summary.txt)).
- **Random programs against a second model.** 50 random runs of the picture chip and 200 of the whole board, with no difference ([proof](logs/release/5373b7b/tia_random.log), [proof](logs/release/5373b7b/system_random.log)).
- **The processor part.** We replayed a public collection of single-instruction test cases: 1.5 million cases, no instruction differs. This is a cross-check, not the main exam ([proof](logs/release/5373b7b/sst.log)).
- **Testing the tests.** We built four deliberately broken boards, and every one is caught ([proof](logs/board-mutants-rtl.log)).

## What went wrong along the way

- **One picture would not match.** One test picture failed in an earlier run, a test about moving sprites sideways. Zura triaged it ([issue](https://github.com/TuriChips/chip-2600/issues/421)) and it now matches ([proof](logs/mvt-hmove-stuck-widths-419.log)).
- **Random testing found three bad seeds.** The picture chip differed from our model on 3 of 6 random runs, in colour only. Zura narrowed it down ([issue](https://github.com/TuriChips/chip-2600/issues/444)), and Ada's change to the sprite-position logic followed ([pull request](https://github.com/TuriChips/chip-2600/pull/492)). The bigger rerun after it shows 0 of 50 ([proof](logs/release/5373b7b/tia_random.log)).
- **The layout broke its own timing rule.** Before a repair step, signals changed too soon after the clock at 891 flip-flop inputs. Leo's flow inserted 217 delay buffers and the check now passes with a small margin ([proof](synth/logs/layout.openroad.log)).
- **A tool picked the wrong part.** The layout tool used a test-probe cell as an ordinary buffer and stopped. Leo removed those cells from its library ([proof](synth/README.md)).

## What it looks like

Our layout is the drawing a factory would need: the colours are layers of metal wiring stacked over the silicon, and the many small rectangles are the logic gates, the tiny switches that do the thinking ([proof](synth/README.md)).

![Our layout of the Atari 2600 board](synth/layout/layout.png)

It is about 0.67 mm on each side, the whole board including the processor ([proof](synth/logs/layout.openroad.log)). The originals used a far coarser process, and ours is a modern open one, so a size gap tells you about decades of factory progress, not about our cleverness.

## What we did not do

We only simulated it; nothing was manufactured. The timing numbers cover one temperature and voltage setting, so we make no claim about speed. We did not model PAL or SECAM picture systems, analog colour, or cartridges that swap memory banks. The real chips start up in an unpredictable state and our random tests do not cover that. Several small behaviours that no document settled are marked unverified in the spec. Nobody has listened to the demo's sound.

## Next up

Chip six on our roadmap is the systolic array, an idea from 1978 that later became the core of machine-learning chips.

---
*For engineers: the full technical write-up, run commands and every log are in the [README](README.md).*
