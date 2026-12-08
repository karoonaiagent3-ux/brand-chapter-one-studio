# BCO-004 Final QC: render v1 (script v1)

Verdict: **REVISE** (checked 8 Dec 2026, 10:30 run)

Files checked:
- YouTube 16:9: BCO-004-long-v1.mp4 (1920x1080, 30 fps, 186.4 s)
- YouTube upload copy: BCO-004-long-v1-yt.mp4 (4.26 MB of 4.60 MB limit, 720p, SSIM 0.986)
- Facebook 9:16: BCO-004-vertical-v1.mp4 (1080x1920, 30 fps, 186.4 s, audio identical to the 16:9 file)
- Looked at: 16:9 contact sheet, 9:16 contact sheet, images/review.jpg, thumbnails A and B (full size and -phone)

## Why REVISE
| Timecode | Issue | Source | Real problem? |
|---|---|---|---|
| 02:12.70 (s15) | Speech heard vs script only 71% | automated QC (speech) | **Likely checker false positive.** ASR wrote "6,500 square meters" as digits, the script has "Six thousand five hundred square metres"; `norm()` does not turn number words into digits. Re-scoring the same heard text with the number spelled out gives 95.6%. The rest of the line (28th of October 1958, first IKEA store, Älmhult) is heard correctly. Final QC may not turn a system REVISE into PASS, so it stays REVISE. |
| 02:21–02:26 (s16), **9:16 only** | Caption box covers the label "of showroom" under "6,500 m²"; the big number also wraps to two lines ("6,500" / "m²") | Final QC by eye (vertical contact sheet 02:25) | **Yes.** Automated layout check (overflow/captions_too_wide) did not catch it. 16:9 version of the same scene is clean. |

Fix options (video_editor):
1. s16 vertical: shorten the stat label (for example `first store · 4,000 m² showroom`) or move the stat block up / shrink the value so it stays on one line and clear of the caption band. Re-render as v2.
2. s15 speech: either fix `studio/qc.py` to compare numbers consistently (spell out or digit-normalise both sides) and re-run QC, or write the narration as "6,500 square metres" so TTS and ASR line up. Both are fine; the re-render for item 1 is needed anyway.

## Other notes (no action required)
- Speech: average 96.1% (English floor 92%). Lowest other segments: s19 02:40.07 85.7% ("Älmhult" heard as "Almholt"), s03b 00:26.36 90.9% ("Elmtaryd. Agunnaryd" heard as "Eltred, a gunnery"). Both above the 85% per-segment line; the names are Swedish and ASR spelling only.
- Year cards count up (s15 shows "1952" mid-animation at 02:13, lands on 1958 by 02:19); s19b timeline reveals items in sequence. Normal.
- 00:31 and 00:37: "Age 5" stat crossfading over the church / lake photos is a transition, not a stuck overlay.
- images/s16.jpg is an unrelated painting (De bedreigde zwaan) but s16 is a stat scene, so it is not used in the render.

## Automated checks (clean)
- No black segments, no freeze, no silences, no jump points (both formats)
- Loudness -14.0 LUFS, true peak -1.3 dBFS; music bed -32.2 LUFS vs voice -20.2 LUFS (12 dB under)
- 105 captions, match the script; 79 on-screen strings, 0 missing glyphs; no layout overflow flagged

## Photos (8 photo scenes, all `ok` in QC report, checked against captions)
| Scene | File | Caption | Match |
|---|---|---|---|
| s02 | IKEA-Museum-August-2016.jpg | The IKEA Museum in Älmhult | yes |
| s03b | Agunnaryds kyrka 2.jpg | Agunnaryd church, Småland | yes |
| s04b | Mockeln (Smaland).jpg | Lake Möckeln, near Älmhult | yes |
| s10 | Ikeagatan, Älmhult.jpg | A street in Älmhult, Sweden | yes (generic caption, does not claim it is the 1953 showroom) |
| s13b | Ikea almhult.jpg | An IKEA store in Älmhult | yes (modern store, caption does not claim 1950s) |
| s17 | IKEA-Museum-August-2016.jpg | The IKEA Museum building today | yes |
| s18 | Ikea Kungen 1965a.jpg | IKEA Kungens Kurva, near Stockholm | yes (1965 photo, "MÖBEL-IKEA" building) |
| s19 | Ingvar Kamprad Haparanda June 2010.jpg | Ingvar Kamprad, later in life | yes |
Crops are fine in both formats. Mid-scene frames could not be pulled because the mp4 is not in the repo; judged from the contact sheets (which sample inside every photo scene) and review.jpg.

## Thumbnails
- A "1943 / IKEA isn't a word / It's a name and a home" and B "1943 / IKEA = 4 words / A name, a farm, a parish": both readable at phone size, match the content.
- Small suggestion for B: "4 words" sits a little oddly next to the video's line "they are not a word"; "IKEA = 4 names" would be tighter. Not blocking.
