# BCO-005 Final QC: render v1 (script v1)

Verdict: **REVISE** (checked 9 Dec 2026, 10:30 run)

The automated QC for v1 says REVISE. This report keeps that result. It is not changed to PASS here.

## Blocking issues (from automated QC, confirmed)
1. **00:00.00, YouTube upload copy** `BCO-005-long-v1-yt.mp4`: SSIM 0.9799 against the master, below the 0.985 minimum (config/studio.json). The 720p copy at 99 kbps is too soft. Fix: re-encode the upload copy at a higher bitrate (it is 4.28 MB of a 4.6 MB limit) or re-render.
2. **01:41.45, s10b** "Today it is known as CJ CheilJedang.": speech match 83% (heard "CJ Child's Day"). Likely the TTS voice saying the Korean name, but the audio could not be heard here, so it stays REVISE. Fix: add a pronunciation hint (e.g. "Cheil-Jedang" as "Chay-il Jeh-dang") for s10 and s10b, re-voice, re-render. s10 (01:34.68) was also heard as "Child Sugar" (99% only because the check is lenient on it); fix both together.

## Lower speech scores (not blocking, check with the re-voice)
- 00:30.53 s04: 87% ("Taegyu" for Daegu).
- 01:52.63 s12: 88% ("first chop" for "first shop").
- 00:22.74 s03a: 94% (Uiryeong, Waseda).

## Visual check (contact sheets 16:9 and 9:16, both thumbnails, -phone files)
- No black frames, no frozen frames, no layout overflow, no captions too wide (automated, both formats).
- Captions on both contact sheets are one or two lines and sit in the caption band; no label touches a caption. No "value on a new line" problem on stat scenes in 9:16 (1938, 1953, 1987, 31 years, Until 1993, B&W).
- 00:31 frame shows "1933": the 1938 count-up mid-animation (manifest value is 1938, 00:37 frame shows 1938). OK.
- Photos match their captions in both formats: fish market Seoul (s02), Lee Byung-chul (s03a), Daegu today (s04b), squid Sokcho (s05b), Busan dock workers 1952 (s09b), sugar refinery Texas (s10b), spinning frame Slater Mill (s11b), Samsung Electronics Suwon (s13), memory chip (s17). s02b "Samsung buildings today" (00:14-00:18) is not on either contact sheet; its source photo (images/s02b.jpg, Samsung Town Seoul) matches the caption, but the mid-scene frame could not be checked because the mp4 files are not in the repo. Check it on the next render.
- Loudness -14.0 LUFS, true peak -1.3 dBFS, no silences or jumps; music bed -31.3 LUFS under voice -20.1 LUFS.
- Thumbnail A "1938 / Samsung sold fish / 31 years before electronics" and B "1938 / Samsung = 3 stars / A grocery shop in Daegu": readable on the phone files, match the content (R3, R4, R5, R7, R14).

## Next step
Video editor: re-voice s10/s10b, fix the upload copy, render v2, run QC. Then Final QC and fact-check again on v2.
