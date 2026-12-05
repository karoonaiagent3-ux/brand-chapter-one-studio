# Make publisher (free plan)

One scenario, started by a Custom Webhook, holding the YouTube and Facebook connections of
karoonaiagent3's Make account (eu1). Import `bco-publisher.blueprint.json`.

| action | what it does | used when |
|---|---|---|
| `yt_upload` | downloads the ≤5 MB copy from a 5-minute GitHub link, uploads to YouTube as private + publishAt 19:00 | first control run after the owner's email approval |
| `yt_api` | YouTube Data API call (status, find by marker, delete) | status after 19:00, retry checks, cancel, test |
| `fb_upload` | Facebook Page video by link (the 9:16 file) | the 19:00 job (`facebook-1900.yml`) |
| `fb_info` | reads the page info, posts nothing | private test |

Why a 5 MB copy: Make's free plan moves files up to 5 MB. The graphics are flat, so a two-pass
encode at ~115 kbps is visually the same (QC requires SSIM ≥ 0.985 against the master).
Facebook does not pass the file through Make (Facebook fetches the link itself).

Publishing switches from the simulator to Make only after `python -m studio.make_check`
passes (control → make_test), which writes `state/make_ready.json`.
