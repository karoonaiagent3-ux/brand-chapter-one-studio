# BCO-003 Final QC: render v2 (script v2)

Verdict: **PASS** (re-check 7 Dec 16:40: automated verdict now PASS, no issues)

Update: the only REVISE item was a checker false positive. studio/qc.py now compares on-screen text with the script's real strings (commit eeaf74b); QC re-run on render v2 with no re-render: automated verdict PASS, 0 issues. Contact sheet re-checked by eye: photos, numbers, chapter cards and captions read correctly, no overlaps.

(Earlier result kept below for the record.)

Previous verdict: REVISE

Files checked:
- YouTube 16:9: BCO-003-long-v2.mp4 (1920x1080, 30 fps, 180.1 s)
- YouTube upload copy: BCO-003-long-v2-yt.mp4 (4.25 MB of 4.60 MB limit, 720p, SSIM 0.986)
- Facebook 9:16: BCO-003-vertical-v2.mp4 (1080x1920, 30 fps, 180.1 s, audio identical to the 16:9 file)

## Why REVISE
| Timecode | Issue | Source |
|---|---|---|
| 00:27.16 | On-screen text `Title: "Loom"` (scene s04b) flagged as "not in the approved script" | automated QC (studio/qc.py check_onscreen) |

Reviewer note: the text `Title: "Loom"` **is** in script v2 (s04b `scene.headline`) and matches R2 (patent No. 1195, 1891, title "Loom").
The flag looks like a checker false positive: `check_onscreen` compares against `json.dumps(script)`, where the double quotes
are escaped as `\"Loom\"`, so a string containing `"` never matches. Final QC is not allowed to turn a system REVISE into PASS,
so this stays REVISE. Fix options (for the owner / video_editor): fix the comparison in studio/qc.py (compare against the raw
script strings, not the JSON-escaped dump) and re-run QC on v2, or change the headline to avoid double quotes
(e.g. `Title: 'Loom'` or `Title: Loom`) in the script and re-render as v3.

## Automated checks (all other items clean)
- Loudness -14.0 LUFS, true peak -1.2 dBFS, no silences, no jump points
- Music bed -31.4 LUFS after gain vs voice -20.0 LUFS (about 11 dB under the voice)
- No black or frozen frames in either version
- 101 captions match the script; 74 on-screen strings, 0 missing glyphs
- Layout: 25 scenes in each version, no overflow, no caption wider than the frame
- Speech (English, needs ≥ 92%): average 0.984; lowest segments s09 0.938 (01:04.5, "Kariya" heard as "Korea"),
  s11 0.941 (01:28.2), both above 0.92. Other mis-hearings ("loo", "threat", "Aluminvention", "in built-in volume")
  are speech-recogniser errors; captions and script read correctly.
- Photos: all 7 photo scenes `ok` with licence and artist (s02 s05 s07b s09 s10b s15 s16)

## Visual review (contact sheets 16:9 and 9:16, thumbnails A/B and -phone)
- Brand bar and EP.03 tag on every frame; captions sit in their box and do not cover headline text
- 00:07 and 01:37 frames show crossfades between scenes (cold open → photo, £100,000 → seed money); the next
  frames (00:13, 01:43) are clean, so these are transitions, not overlapping text
- Photos vs captions, both formats: s02 Toyoda loom ✔, s05 replica power loom ✔, s07b Type G loom ✔,
  s09 museum building ✔ (caption says museum, does not claim Kariya), s10b statue of Kiichiro ✔, s15 green G1 truck ✔,
  s16 black Model AA ✔ (caption says replica). Checked from contact-sheet frames at each photo scene; no -mid frames
  are stored in the repo, so the mid-scene frame check is from the contact sheet only.
- No crop problems in 9:16: photos sit inside the frame, long headlines wrap ("The carpenter's son", "The son with another dream")
- Spelling: Toyoda/Toyota used correctly (family/company before 1936 = Toyoda; brand = Toyota); Kiichiro spelled correctly on screen
- Thumbnail A "1890 · Toyota started with looms · Not cars. Machines that weave cloth" matches s01/s04
- Thumbnail B "1929 · A loom patent, then cars · The Toyoda patent deal" matches s11/s12
- Phone versions (320 px) of both thumbnails are readable; year, headline and orange strip are clear; logo is small but visible
