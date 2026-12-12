# BCO-007 Final QC: render v4 (script v1)

Verdict: **PASS** (checked 12 Dec 2026, 10:20 Bangkok)

- Render v2 (first look): s14 photo `File:Mercedes Gleitz portrait crop.jpg` was 155x185 px, blown up about 5x on screen, so it was pixelated. Replaced it with `File:Miss Gleitze (CNews) - btv1b53201206j.jpg` (BnF / Agence Rol, June 1928, public domain, 6217x8666) and re-rendered.
- Render v3: photo sharp, but the centre crop cut her head off in both formats (playbook 11). Added `focus_y: 0.32` to the s14 scene (new option in studio/scenes.py) and re-rendered.
- Render v4: frames at 2:13.5 and 2:17.5 in 16:9 and 9:16 show her face clearly, sharp, caption "Mercedes Gleitze, swimmer" matches the photo. All other photo scenes unchanged since v2 (same files, `photos` all ok).
- Automated QC v4: PASS, no issues. Speech 0.993 (v2 0.989). Lowest segment s12b 94% ("Montres Rolex S.A." heard as "Manna's Rolex essay"), above the 85% line. s03a La Chaux-de-Fonds 90% → 96% and s14 Gleitze 92% → 99% after the pronunciation map (IMP-011).
- Loudness -14.0 LUFS, true peak OK, no black/frozen frames, no overflow in either format, 107 captions match the script.
- YouTube upload copy: 720p, 4.56 MB (limit 4.6), SSIM 0.988.
- Thumbnails A ("1908 · ROLEX = ?") and B ("1905 · Started in London") read correctly and match the content.
