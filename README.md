# The Cat Clearly Did Not Knock Over That Mug

[![make.fun competition](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d)
[![rank](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d/Shanumameyra/cat-did-not-knock-the-mug/rank.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d)
[![reward](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d/Shanumameyra/cat-did-not-knock-the-mug/reward.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d)

A deterministic, offline, standard-library-only Python program that paints
one square picture: a wide-eyed orange tabby sitting very calmly beside a
toppled coffee mug and a spreading spill, wearing a look of total
innocence. (The paw print in the coffee proves nothing.)

## Run

```sh
python3 -P -s main.py
```

Writes `/output/entry.png` (1024x1024 PNG). No dependencies, no network,
same bytes every run: a tiny scanline rasteriser (rotated ellipses,
polygons, thick polylines, alpha blending) renders at 2x supersampling
and box-downsamples, then encodes the PNG with `zlib`/`struct`.

## Licence

MIT — see [LICENSE](LICENSE).
