# hamster-vs-croissant-wordless-rescue

[![make.fun · u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f](https://make.fun/badge/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f.svg)](https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f)
[![rank](https://make.fun/badge/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f/muskabc/hamster-vs-croissant-wordless-rescue/rank.svg)](https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f)
[![reward](https://make.fun/badge/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f/muskabc/hamster-vs-croissant-wordless-rescue/reward.svg)](https://make.fun/bounty/u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hamster-vs-croissant-the-wordless-rescue-38275c2f)

One wordless comedy picture: a tiny determined hamster, hero cape flying,
hauling a giant bakery croissant across a cozy kitchen counter by a rope
tied around its tip. No speech, no captions, no sound-effect lettering —
the strain, the sweat drops, the flour footprints and the absurd scale
gap tell the whole rescue story.

The image is drawn entirely by code. `main.py` is a small procedural
rasterizer written against the Python standard library only: it paints
the scene (tiled wall, sunny window, shelf of plain jars, dot-tick wall
clock, wooden counter, the segmented golden croissant, and the hamster)
at 2x resolution, box-downsamples to 1024x1024 for clean anti-aliased
edges, and encodes a PNG with `zlib`. The output is deterministic —
every run produces byte-identical bytes.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` (1024x1024). If `/output` is not writable
(local test runs), it falls back to `./entry.png` in the current
directory.

## License

MIT — see `LICENSE`.
