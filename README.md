# Glow Under 499: automated Reels pipeline

This repo makes and posts faceless Hinglish budget-beauty Reels automatically, using only free tools.

| What | How | When |
|---|---|---|
| Make a Reel | `src/render.py`: text slides (Pillow) + Hindi female voice (Edge TTS `hi-IN-SwaraNeural`) + ffmpeg | Every post run |
| Post it | `src/post_next.py`: official Instagram API (resumable upload) | 12:30, 18:30, 21:30 IST (`post.yml`) |
| Comment keyword → DM | `src/dm_bot.py`: one private reply per commenter (Meta rule), plus a short public reply | Hourly (`dm.yml`) |
| Link-in-bio page | `src/build_linkpage.py` → `docs/index.html` on GitHub Pages | After each post |
| Token refresh | `src/refresh_token.py` (needs the `GH_PAT` secret) | 1st and 15th of each month |

## Content
`content/queue.json` holds the Reel queue. Each Reel has:
- a hook
- 3-5 product cards, each with an Amazon search query or a product URL
- a comment keyword

The Reel's `id` is its number on the link page ("#12 in bio").

Optional fields:
- `"format": "haul"`: a 3 s hook (Anaya + a stack of 4 products), then exactly 4 cards at about 2 s each with hard cuts and push-ins, and a faster voice (`haul_voice_rate`). Keep each card `vo` to 2–4 words.
- `"set"`: Anaya's fixed location, `vanity`, `shelf` or `mirror` (files in `assets/sets/`). If left out, it rotates by `id`; `""` turns it off and uses the pastel pattern.
- `"voice_rate"`: overrides the voice speed for this Reel only.

Persona: the `catchphrase` / `catchphrase_vo` fields in `config.json` close every default CTA, and the catchphrase also appears on the CTA slide and in the caption. The full character bible is `../ANAYA_CHARACTER.md`.

Rules every Reel follows:
- The `Ad • Affiliate • AI voiceover` label is on screen for the whole Reel (ASCI).
- Every caption starts with `#Ad | Affiliate link` and includes the Amazon disclosure.
- No "I used / I tested" claims.
- No Amazon product images.
- Prices are never stated as fixed.

## Settings
`config.json`:
- `amazon_tag`: your Associates Store ID. **Posting stays off until this is set.**
- `pages_url`: the link-page URL.
- `handle`, `voice`, `voice_rate`.

Secrets (repo → Settings → Secrets → Actions):
- `IG_ACCESS_TOKEN`
- `GH_PAT` (optional, for automatic token refresh)

## Manual controls
Actions → **Post Reel** → Run workflow. Options: dry run, Trial Reel, specific Reel number.

## Test locally
```
pip install -r requirements.txt
cd src && python render.py 1 2 3     # writes out/reel_001.mp4 ...
```
