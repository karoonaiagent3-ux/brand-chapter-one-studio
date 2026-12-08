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

## Changes approved 8 Dec 2026 (IMP-005, IMP-007): make them in the Make editor

Importing the blueprint again would drop the webhook (its `hook` is empty in the file), so these
are made by hand in the existing scenario:

1. **Upload a Video** (module 4): *Contains synthetic media* = **Yes**; under advanced settings *Embeddable* = **Yes** (owner approved embedding and public view counts on 8 Dec; the view count is turned on after upload through `yt_api`).
2. **Make an API Call** (module 6): *Method* must be mapped to `{{1.method}}` (Map switch on).
   On 8 Dec it was fixed to GET again, so every PUT arrived as a GET and failed with
   "[400] No filter selected" (run log). Fixed in the editor on 8 Dec 14:1x; the Content-Type header
   was already there. Done: items 1 and 2 (8 Dec, verified by updating the 5 published videos).
3. **New route `yt_thumb`**: router → add route with filter `action` = `yt_thumb` →
   HTTP *Get a file* (URL `{{1.image_url}}`) → YouTube *Set a Video Thumbnail*
   (Video ID `{{1.video_id}}`, Thumbnail data = the HTTP file) → Webhook response
   `{"ok":true}` with header `content-type: application/json`.
   Custom thumbnails need a phone-verified channel (youtube.com/verify).
   Route added in the editor on 8 Dec (modules 13, 14, 16). First test on BCO-003 reached YouTube and got
   [403] "doesn't have permissions to upload and set custom video thumbnails": the BCO channel itself
   still needs intermediate features (Studio > Settings > Channel > Feature eligibility).
