# Cartoon Shorts (`studio.toon`)

The 9:16 file of every episode (`<ID>-vertical-vN.mp4`, posted to Facebook as a Reel, and short
enough for YouTube Shorts) is a **cartoon Short**: the whole story, told by **Chap**, the channel's
host, with an original cast in **Style B · Ink Blueprint** (spec: `bco/brand/illustration-style.md`):
paper #F6F3EC with a 54 px grid, 7 px ink outlines, white and #E4DFD3 fills, and orange #FF5100 only
on Chap's hoodie, the label line and 1–2 small points. No gradients, shading, textures or tints; the
camera is still and shots fade through paper. Everything on screen is drawn in code, so it is owned
by the channel.

- It narrates every segment of `script.json` **except** the outro and channel-promo lines
  ("Today on Brand Chapter One…", "Subscribe…"). It never says "watch the full video".
- Same voice as the long video. If the cut is longer than 178 s, the voice is sped up (pitch kept)
  up to x1.15. If it is still longer than 180 s it posts on Facebook fine but is not ready for
  YouTube Shorts: add more segments to `"drop"` (QC shows `shorts_ready`).
- Shot list: `content/<ID>/toon.json`. Without one, a plain automatic shot list is used
  (Chap talking + chips). A broken `toon.json` also falls back to automatic, and QC marks REVISE.

```bash
python -m studio.toon content/BCO-xxx --write-auto                  # starting point
python -m studio.toon content/BCO-xxx --check                       # validate
python -m studio.toon content/BCO-xxx --stills --placeholder-voice  # preview/BCO-xxx-toon-stills.jpg (fast)
python -m studio.toon content/BCO-xxx                               # full preview video with the real voice
```

Full example: `content/BCO-006/toon.json`.

## toon.json

```json
{
 "version": 1,
 "drop": ["s02b", "s20"],
 "cast": {"adi": {"preset": "man_vest", "label": "Adi"}},
 "shots": [
  {"bg": "workshop", "segments": ["s03", "s04"],
   "actors": [{"who": "adi", "x": 680, "enter": "right", "label": true,
               "track": [{"at": "s04", "pose": "hammer"}, {"at": "s04+60%", "pose": "hold_up", "hold": "spike_shoe"}]}],
   "overlays": [{"type": "chip", "text": "1919 · A WORKSHOP", "at": "s04"}]}
 ]
}
```

**Shots** must list every kept segment once, in script order. A shot is one place (`bg`).

**Times** (`at`, `from`, `until`, `strike`, `reveal`): `shot` (shot start), `end` (shot end),
`s04` (segment start), `s04.end`, plus an offset `+1.2` / `-0.5` seconds or `+40%` of the segment.

**bg**: study, workshop, street_night, split_night (dashed line down the middle), town, track, field,
memorial, office, factory, city, shop.

**cast** presets: man_vest, man_suit, woman_apron, woman_dress, runner, runner_bun, player_light,
player_dark, boss_navy, boss_gray, worker, towny, old_man. Override any of: `shirt`, `jacket`, `stripe`, `hair`
(palette key: white, grid, ink; old [r,g,b] values snap to the nearest), `hairstyle` (cap, side,
slick, bun, curl, bald), `vest`, `glasses`, `tie`, `apron`, `bib`, `dress`, `mustache`, `beard`, `label`. `chap` is always available and cannot be changed.
Real people are drawn as generic toon characters, never as likenesses; name them with `label`.

**actors**: `who`, `x` (0–1080), `y` (feet line, default 1600; the floor line is at 1500), `scale` (default 1.0;
use ~0.8 to push someone back), `face`
(-1 left, 0 front, 1 right), `from`/`until`, `enter` (left/right), `moves`
`[{"at", "x", "dur", "run"}]`, `track` `[{"at", "pose", "mood", "face", "hold", "hand"}]`,
`label` (true = cast label), `talk` (lip-sync to the narration; default only Chap), `peek` (upper
body rising from the floor line).
- poses: idle, talk, talk_left, wave, cheer, point_right, point_left, shrug, hold_up, hold_up_left,
  offer, offer_left, hammer, work, hands_up, arms_out, think, run, walk, kick
- moods: calm, angry, sad, shock
- hold / prop kinds: shoe, spike_shoe, white_shoe, ball, box, coin, paper, lightbulb

**Shot header**: every frame has the logo top-right and, in the top 20 %, an orange label line
(the current `chip`) over an ink headline: the shot's `title` (text, wrapped to max 2 lines, or a
list of lines). Keep titles short (about 3–6 words). `crosshairs` (default 3) sets how many `+`
marks are scattered on the shot (spec: 2–4).

**overlays** (`at`, optional `until`):
- `chip` the label line: years, numbers, names, uppercase. `|` breaks the line. Lasts until the next chip.
- `hook` replaces the headline while it shows (`lines`, max 2), e.g. the question in the first shot.
- `focus` dashed orange circle on the one detail that matters (`x`, `y`, `r`); max one per shot.
- `dim` blueprint dimension line with a small uppercase label (`x0`, `x1`, `y`, `text`).
- `board` white sign with an ink outline: `text`, optional `new` + `strike` + `reveal` (old name crossed out, new name
  appears), or `sub` (small second line), `x`, `y`, `scale`. The strike line is orange.
- `tag` blueprint name label with a leader line (`text`, `x`, `y`, `dur`); `prop` (`kind`, `x`, `y`, `scale`);
  `ball` (`path` [[x,y],…], `period`, `height`); `marks` (`text` "?", `points`);
  `portrait` (`who`, `x`, `y`, `caption`); `crack` (`x`, `y`); `crowd` (`who`, `n`, `x`, `dx`, `y`, `scale`, `face`).

Keep boards and marks out of the header (y < ~480) and the subtitle bar (y ~1650–1830); characters
stand between the floor line and the bar. Never draw other brands' logos, stripes or wordmarks:
brand names appear only as plain text on boards.
Chips and boards may only state what the narration and research say (same rules as on-screen text in the long video).
