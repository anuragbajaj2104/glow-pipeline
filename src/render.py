"""Render one Reel (1080x1920 MP4) from a queue item.

Look: pastel "girly" theme (hearts, sparkles, polaroid product cards, washi tape),
product picture on every card, and word-by-word captions synced to the voiceover.
The ASCI disclosure label ("Ad - Affiliate - AI voiceover") is on every frame.
"""
import asyncio
import math
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

import edge_tts
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common import ROOT, load_config
from media import heart, product_image, sparkle

W, H = 1080, 1920
FPS = 30
LEFT, RIGHT_SAFE, TOP_SAFE = 80, 170, 100   # Instagram buttons sit on the right
TEXT_W = W - LEFT - RIGHT_SAFE
CENTER_X = LEFT + TEXT_W // 2
CAP_Y, CAP_H = 1290, 190                     # caption band, above Instagram's bottom overlay

FONTS = ROOT / "assets" / "fonts"
ANAYA_DIR = ROOT / "assets" / "anaya"   # AI-generated pictures of the Anaya persona (optional)
DISCLOSURE = "Ad  •  Affiliate  •  AI voiceover"
DISCLOSURE_ANAYA = "Ad  •  Affiliate  •  AI-generated"


def anaya_photos():
    if not ANAYA_DIR.exists():
        return []
    return sorted(p for p in ANAYA_DIR.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))


def anaya_photo(item_id, size):
    """Square, face-centred crop of one Anaya picture (rotates through the set by Reel id)."""
    photos = anaya_photos()
    if not photos:
        return None
    im = Image.open(photos[item_id % len(photos)]).convert("RGB")
    w, h = im.size
    side = min(w, h)
    top = int(min(h - side, h * 0.04))  # portraits: keep the face, drop the bottom
    im = im.crop(((w - side) // 2, top, (w - side) // 2 + side, top + side))
    return im.resize((size, size), Image.LANCZOS)


def scene_paths(item):
    """Anaya pictures for 'scenes' Reels (file names inside assets/anaya/)."""
    return [ANAYA_DIR / s for s in item.get("scenes", []) if (ANAYA_DIR / s).exists()]


SETS_DIR = ROOT / "assets" / "sets"     # Anaya's fixed "filming locations" (empty rooms, no people)
SET_ROTATION = ["vanity", "shelf", "mirror"]


def set_path(item):
    """Fixed location for this Reel: item["set"] (a name in assets/sets/), or one picked by Reel id.
    "set": "" turns it off (plain pastel background)."""
    name = item.get("set")
    if name is None:
        names = [n for n in SET_ROTATION if (SETS_DIR / f"{n}.jpg").exists()]
        name = names[item["id"] % len(names)] if names else ""
    p = SETS_DIR / f"{name}.jpg"
    return p if name and p.exists() else None


def stage(item, pal, seed, blur=14, veil=0.35):
    """Slide background: Anaya's fixed set (softened so text stays readable), else the pastel pattern."""
    p = set_path(item)
    return scene_bg(p, blur=blur, veil=veil, fade=False) if p else background(pal, seed)


def is_haul(item):
    return item.get("format") == "haul"


def _cover(im, w, h):
    k = max(w / im.width, h / im.height)
    im = im.resize((math.ceil(im.width * k), math.ceil(im.height * k)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def scene_bg(path, blur=0, veil=0, fade=True):
    """Anaya picture filling the 1080x1920 frame; optional blur and white veil (for card slides).
    Portrait-ish pictures (e.g. 4:5) are shown full width at the top over a blurred copy of themselves."""
    im = Image.open(path).convert("RGB")
    im = im.crop((0, 0, im.width, int(im.height * 0.94)))  # drop the free generator's bottom watermark
    if im.height / im.width < (H / W) * 0.9:
        base = _cover(im, W, H).filter(ImageFilter.GaussianBlur(40))
        fg = im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)
        mask = Image.new("L", fg.size, 255)
        md = ImageDraw.Draw(mask)
        edge = 220
        for i in range(edge):
            md.line([(0, fg.height - edge + i), (W, fg.height - edge + i)], fill=int(255 * (1 - i / edge)))
        base.paste(fg, (0, 0), mask)
        im = base
    else:
        im = _cover(im, W, H)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if veil:
        im = Image.blend(im, Image.new("RGB", (W, H), (255, 255, 255)), veil)
    if fade:  # soft dark fade at the bottom so white text stays readable over the photo
        mask = Image.new("L", (1, H), 0)
        for yy in range(H):
            t = max(0.0, (yy - H * 0.45) / (H * 0.55))
            mask.putpixel((0, yy), int(150 * t ** 1.4))
        im.paste((40, 12, 32), (0, 0), mask.resize((W, H)))
    return im


def ai_sticker(d, x, y, pal):
    """Round 'AI' sticker so the persona is clearly labelled in the picture itself."""
    r = 58
    d.ellipse((x - r, y - r, x + r, y + r), fill=pal["accent"], outline=(255, 255, 255), width=7)
    f = font(56)
    w = d.textlength("AI", font=f)
    d.text((x - w / 2, y - line_h(f, 0.5)), "AI", font=f, fill=(255, 255, 255))

PALETTES = [  # soft pastel themes
    dict(bg1=(255, 236, 244), bg2=(255, 204, 225), soft=(255, 244, 248), ink=(112, 28, 72),
         accent=(255, 92, 150), accent2=(255, 190, 90), tape=(255, 170, 205)),
    dict(bg1=(245, 238, 255), bg2=(222, 206, 255), soft=(250, 246, 255), ink=(72, 40, 128),
         accent=(160, 108, 255), accent2=(255, 150, 200), tape=(205, 185, 255)),
    dict(bg1=(255, 243, 235), bg2=(255, 212, 200), soft=(255, 249, 244), ink=(124, 48, 36),
         accent=(255, 118, 104), accent2=(255, 196, 120), tape=(255, 190, 170)),
    dict(bg1=(236, 251, 246), bg2=(255, 220, 236), soft=(246, 253, 250), ink=(48, 92, 84),
         accent=(255, 104, 160), accent2=(120, 210, 190), tape=(170, 230, 214)),
]


def font(size, weight="ExtraBold"):
    f = ImageFont.truetype(str(FONTS / "Baloo2-Variable.ttf"), size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(map(str, cmd))[:600]}\n{proc.stderr[-2500:]}")
    return proc


def media_duration(path):
    proc = subprocess.run([ffmpeg_exe(), "-i", str(path)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", proc.stderr)
    if not m:
        raise RuntimeError(f"could not read duration of {path}")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿️]")


def clean(text):
    return re.sub(r"\s+", " ", _EMOJI.sub("", text or "")).strip()


# --- drawing helpers -----------------------------------------------------------
def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit(draw, text, max_size, min_size, max_w, max_lines, weight="ExtraBold"):
    size = max_size
    while size >= min_size:
        fnt = font(size, weight)
        lines = wrap(draw, text, fnt, max_w)
        if len(lines) <= max_lines and all(draw.textlength(l, font=fnt) <= max_w for l in lines):
            return fnt, lines
        size -= 4
    fnt = font(min_size, weight)
    return fnt, wrap(draw, text, fnt, max_w)[:max_lines]


def line_h(fnt, k=1.0):
    a, d = fnt.getmetrics()
    return int((a + d) * k)


def draw_lines(draw, lines, fnt, y, fill, k=0.95, cx=CENTER_X, stroke=0, stroke_fill=None):
    for line in lines:
        w = draw.textlength(line, font=fnt)
        draw.text((cx - w / 2, y), line, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        y += line_h(fnt, k)
    return y


def pill(draw, text, fnt, cx, y, bg, fg, pad_x=34, pad_y=10):
    w = draw.textlength(text, font=fnt)
    h = line_h(fnt, 0.82)
    box = (cx - w / 2 - pad_x, y, cx + w / 2 + pad_x, y + h + 2 * pad_y)
    draw.rounded_rectangle(box, radius=(h + 2 * pad_y) // 2, fill=bg)
    draw.text((cx - w / 2, y + pad_y - line_h(fnt, 0.08)), text, font=fnt, fill=fg)
    return box[3]


def bow(d, cx, cy, s, fill, knot):
    d.polygon([(cx, cy), (cx - 2.2 * s, cy - 1.2 * s), (cx - 2.2 * s, cy + 1.2 * s)], fill=fill)
    d.polygon([(cx, cy), (cx + 2.2 * s, cy - 1.2 * s), (cx + 2.2 * s, cy + 1.2 * s)], fill=fill)
    d.polygon([(cx - 0.4 * s, cy), (cx - 1.3 * s, cy + 2.4 * s), (cx - 0.5 * s, cy + 2.2 * s)], fill=fill)
    d.polygon([(cx + 0.4 * s, cy), (cx + 1.3 * s, cy + 2.4 * s), (cx + 0.5 * s, cy + 2.2 * s)], fill=fill)
    d.ellipse((cx - 0.55 * s, cy - 0.55 * s, cx + 0.55 * s, cy + 0.55 * s), fill=knot)


def background(pal, seed):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(pal["bg1"][i] + (pal["bg2"][i] - pal["bg1"][i]) * t) for i in range(3)))
    # polka dots
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    for yy in range(0, H, 90):
        for xx in range((yy // 90) % 2 * 45, W, 90):
            dd.ellipse((xx - 5, yy - 5, xx + 5, yy + 5), fill=(255, 255, 255, 110))
    img.paste(dots, (0, 0), dots)
    # soft glow blobs + scattered hearts and sparkles
    rnd = random.Random(seed)
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(deco)
    for _ in range(4):
        r = rnd.randint(180, 360)
        x, y = rnd.randint(-80, W + 80), rnd.randint(-80, H + 80)
        gd.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(60, 110)))
    deco = deco.filter(ImageFilter.GaussianBlur(70))
    img.paste(deco, (0, 0), deco)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(9):
        x, y = rnd.choice([rnd.randint(20, 120), rnd.randint(W - 200, W - 60)]), rnd.randint(260, 1250)
        if rnd.random() < 0.5:
            heart(d, x, y, rnd.randint(14, 26), pal["accent"] + (150,))
        else:
            sparkle(d, x, y, rnd.randint(16, 30), (255, 255, 255, 230))
    return img


def header(img, pal, cfg):
    d = ImageDraw.Draw(img)
    label = DISCLOSURE_ANAYA if anaya_photos() else DISCLOSURE
    pill(d, label, font(32, "SemiBold"), CENTER_X, TOP_SAFE, (255, 255, 255), pal["ink"], 26, 6)
    handle = cfg.get("handle", "")
    if handle:
        f = font(36, "Bold")
        w = d.textlength(handle, font=f)
        x = CENTER_X - w / 2
        d.text((x, TOP_SAFE + 64), handle, font=f, fill=pal["ink"], stroke_width=5, stroke_fill=(255, 255, 255))
        heart(d, int(x - 24), TOP_SAFE + 90, 11, pal["accent"])


def shadowed_paste(img, layer, x, y, blur=18, offset=14, alpha=60):
    sh = Image.new("RGBA", (layer.width + 80, layer.height + 80), (0, 0, 0, 0))
    mask = layer.split()[-1] if layer.mode == "RGBA" else Image.new("L", layer.size, 255)
    sh.paste((0, 0, 0, alpha), (40, 40), mask)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    img.paste(sh, (x - 40, y - 40 + offset), sh)
    img.paste(layer, (x, y), layer if layer.mode == "RGBA" else None)


def polaroid(photo, title, pal, angle, badge=None):
    """White polaroid frame with photo, title, washi tape and an optional number heart."""
    pw, ph = photo.size
    tw = pw + 60
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    tf, tl = fit(probe, title, 76, 46, pw - 20, 2) if title else (None, [])
    th = pw + 60 + (len(tl) * line_h(tf, 0.92) + 40 if tl else 40)
    card = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, tw - 1, th - 1), 26, fill=(255, 255, 255, 255))
    mask = Image.new("L", photo.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), 18, fill=255)
    card.paste(photo, (30, 30), mask)
    if tl:
        draw_lines(cd, tl, tf, 30 + ph + 22, pal["ink"], 0.92, cx=tw // 2)
    if badge is not None:
        heart(cd, 78, 92, 46, pal["accent"])
        bf = font(52)
        bw = cd.textlength(str(badge), font=bf)
        cd.text((78 - bw / 2, 52), str(badge), font=bf, fill=(255, 255, 255))
    # washi tape
    tape = Image.new("RGBA", (220, 64), pal["tape"] + (200,))
    td = ImageDraw.Draw(tape)
    for i in range(0, 220, 28):
        td.line([(i, 0), (i + 20, 64)], fill=(255, 255, 255, 90), width=8)
    tape = tape.rotate(-6, expand=True, resample=Image.BICUBIC)
    card.paste(tape, (tw // 2 - tape.width // 2, -18), tape)
    return card.rotate(angle, expand=True, resample=Image.BICUBIC)


# --- slides --------------------------------------------------------------------
def slide_hook_anaya(item, pal, cfg, face):
    """Hook slide with Anaya: her polaroid (with AI sticker) + first product, hook text below."""
    img = stage(item, pal, item["id"], blur=8, veil=0.3)
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    y = 250
    kicker = clean(item.get("kicker", ""))
    if kicker:
        y = pill(d, kicker.upper(), font(42), CENTER_X, y, pal["accent"], (255, 255, 255)) + 20
    pol = polaroid(face, "Anaya", pal, angle=-4)
    ax, ay = LEFT - 20, y
    cards = item.get("cards", [])
    if cards:
        ph = product_image(cards[0], 300, 300, pal, item["id"] * 7)
        prod = polaroid(ph, "", pal, angle=7)
        shadowed_paste(img, prod, W - RIGHT_SAFE - prod.width + 90, ay + 150)
        shadowed_paste(img, pol, ax, ay)
    else:
        shadowed_paste(img, pol, CENTER_X - pol.width // 2, ay)
        ax = CENTER_X - pol.width // 2
    d = ImageDraw.Draw(img)
    ai_sticker(d, ax + pol.width - 70, ay + 70, pal)
    y = ay + pol.height + 10
    fnt, lines = fit(d, clean(item["hook"]["text"]), 92, 58, TEXT_W, 3)
    while y + len(lines) * line_h(fnt, 0.92) > CAP_Y - 10 and fnt.size > 58:
        fnt, lines = fit(d, clean(item["hook"]["text"]), fnt.size - 6, 58, TEXT_W, 3)
    draw_lines(d, lines, fnt, y, pal["ink"], 0.92, stroke=8, stroke_fill=(255, 255, 255))
    return img


def slide_scene(item, pal, cfg, path, text=None):
    """Full-screen Anaya picture, AI sticker, big text in the lower third."""
    img = scene_bg(path)
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    ai_sticker(d, W - RIGHT_SAFE - 10, TOP_SAFE + 200, pal)
    if text:
        fnt, lines = fit(d, clean(text), 92, 58, TEXT_W, 3)
        y = CAP_Y - 30 - len(lines) * line_h(fnt, 0.92)
        draw_lines(d, lines, fnt, y, (255, 255, 255), 0.92, stroke=9, stroke_fill=pal["ink"])
    return img


def slide_cta_scene(item, pal, cfg, path):
    img = scene_bg(path)
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    ai_sticker(d, W - RIGHT_SAFE - 10, TOP_SAFE + 200, pal)
    top = 780
    signature(d, cfg, pal, top - 90, on_photo=True)
    d.rounded_rectangle((LEFT, top, W - RIGHT_SAFE, CAP_Y - 20), 44, fill=(255, 255, 255))
    y = draw_lines(d, ["Links chahiye? Comment karo"], font(48, "Bold"), top + 34, pal["ink"])
    y = pill(d, item["cta"]["keyword"].upper(), font(112), CENTER_X, y + 6, pal["accent"], (255, 255, 255), 56, 14)
    y = draw_lines(d, ["DM mein bhej dungi"], font(50, "Bold"), y + 22, pal["ink"])
    draw_lines(d, [f"ya bio mein #{item['id']}"], font(44, "Bold"), y, pal["accent"])
    return img


def slide_hook_haul(item, pal, cfg):
    """Haul hook: Anaya's polaroid + the whole haul fanned out like a stack she just unboxed."""
    img = stage(item, pal, item["id"], blur=6, veil=0.25)
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    y = pill(d, clean(item.get("kicker") or "Amazon haul").upper(), font(46), CENTER_X, 250,
             pal["accent"], (255, 255, 255)) + 30
    face = anaya_photo(item["id"], 360)
    if face is not None:
        pol = polaroid(face, "Anaya", pal, angle=-5)
        shadowed_paste(img, pol, LEFT - 30, y)
        d = ImageDraw.Draw(img)
        ai_sticker(d, LEFT - 30 + pol.width - 60, y + 60, pal)
    cards = item.get("cards", [])[:4]
    spots = [(520, -10), (735, 90), (530, 270), (745, 370)]  # right-hand column, zig-zag stack
    for i in reversed(range(len(cards))):  # draw #1 last so it sits on top
        ph = product_image(cards[i], 210, 210, pal, item["id"] * 13 + i)
        mini = polaroid(ph, "", pal, angle=(8, -6, 6, -8)[i], badge=i + 1)
        sx, sy = spots[i]
        shadowed_paste(img, mini, min(sx, W - mini.width - 10), y + sy)
    d = ImageDraw.Draw(img)
    fnt, lines = fit(d, clean(item["hook"]["text"]), 92, 58, TEXT_W, 2)
    yy = CAP_Y - 30 - len(lines) * line_h(fnt, 0.92)
    draw_lines(d, lines, fnt, yy, pal["ink"], 0.92, stroke=9, stroke_fill=(255, 255, 255))
    return img


def slide_card_haul(item, idx, pal, cfg):
    """One haul item: big polaroid, 'n/4' counter, one short line. Meant to be on screen ~2 s."""
    card = item["cards"][idx]
    img = stage(item, pal, item["id"] * 31 + idx, blur=12, veil=0.3)
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    pill(d, f"{idx + 1}/{len(item['cards'])}", font(44), CENTER_X, 220, pal["accent"], (255, 255, 255), 30, 6)
    photo = product_image(card, 640, 560, pal, item["id"] * 13 + idx)
    pol = polaroid(photo, clean(card["title"]), pal, angle=(-3 if idx % 2 else 3))
    shadowed_paste(img, pol, CENTER_X - pol.width // 2, 290)
    d = ImageDraw.Draw(img)
    y = 290 + pol.height + 6
    if card.get("sub") and y + 70 < CAP_Y:
        sf, sl = fit(d, clean(card["sub"]), 44, 34, TEXT_W - 60, 1, "SemiBold")
        bh = line_h(sf, 0.9) + 26
        d.rounded_rectangle((LEFT, y, W - RIGHT_SAFE, y + bh), 30, fill=(255, 255, 255))
        draw_lines(d, sl, sf, y + 8, pal["ink"], 0.9)
    return img


def slide_hook(item, pal, cfg):
    if is_haul(item):
        return slide_hook_haul(item, pal, cfg)
    scenes = scene_paths(item)
    if scenes:
        return slide_scene(item, pal, cfg, scenes[0], item["hook"]["text"])
    face = anaya_photo(item["id"], 440)
    if face is not None:
        return slide_hook_anaya(item, pal, cfg, face)
    img = background(pal, item["id"])
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    y = 300
    kicker = clean(item.get("kicker", ""))
    if kicker:
        bow(d, CENTER_X, y + 6, 22, pal["accent"], pal["accent2"])
        y = pill(d, kicker.upper(), font(46), CENTER_X, y + 50, pal["accent"], (255, 255, 255)) + 30
    fnt, lines = fit(d, clean(item["hook"]["text"]), 100, 64, TEXT_W, 3)
    y = draw_lines(d, lines, fnt, y, pal["ink"], 0.92, stroke=8, stroke_fill=(255, 255, 255)) + 10
    # product teaser: small fan of the first two products (show the product in the first frame)
    cards = item.get("cards", [])[:2]
    room = CAP_Y - 20 - y
    if cards and room > 260:
        size = min(320, room - 130)  # polaroid frame + tilt add ~120 px
        for i, c in enumerate(cards):
            ph = product_image(c, size, size, pal, item["id"] * 7 + i)
            pol = polaroid(ph, "", pal, angle=(8 if i == 0 else -7))
            x = CENTER_X - pol.width // 2 + (-150 if i == 0 else 150) * (1 if len(cards) > 1 else 0)
            shadowed_paste(img, pol, int(x), int(y + (20 if i else 0)))
    return img


def slide_card(item, idx, pal, cfg):
    if is_haul(item):
        return slide_card_haul(item, idx, pal, cfg)
    card = item["cards"][idx]
    scenes = scene_paths(item)
    if scenes:  # blurred Anaya picture behind the product card
        img = scene_bg(scenes[(idx + 1) % len(scenes)], blur=22, veil=0.45)
    else:
        img = stage(item, pal, item["id"] * 31 + idx)
    header(img, pal, cfg)
    size = 600
    photo = product_image(card, size, size - 60, pal, item["id"] * 13 + idx)
    pol = polaroid(photo, clean(card["title"]), pal, angle=(-3 if idx % 2 else 3), badge=idx + 1)
    x = CENTER_X - pol.width // 2
    shadowed_paste(img, pol, x, 230)
    d = ImageDraw.Draw(img)
    y = 230 + pol.height + 10
    if card.get("sub"):
        sf, sl = fit(d, clean(card["sub"]), 44, 34, TEXT_W - 60, 2, "SemiBold")
        bh = len(sl) * line_h(sf, 0.9) + 26
        if y + bh < CAP_Y - 10:
            d.rounded_rectangle((LEFT, y, W - RIGHT_SAFE, y + bh), 30, fill=(255, 255, 255))
            draw_lines(d, sl, sf, y + 8, pal["ink"], 0.9)
            y += bh + 10
    foot = clean(card.get("foot", "Check today's price"))
    if foot and y + 50 < CAP_Y:
        draw_lines(d, [foot], font(38, "Bold"), y, pal["accent"])
    return img


def signature(d, cfg, pal, y, on_photo=False):
    """Anaya's catchphrase, e.g. 'Mehenga nahi, smart lo!' with a heart."""
    text = clean(cfg.get("catchphrase", ""))
    if not text:
        return y
    f = font(50)
    w = d.textlength(text, font=f)
    x = CENTER_X - w / 2 + 18
    fill, stroke = ((255, 255, 255), pal["ink"]) if on_photo else (pal["accent"], (255, 255, 255))
    d.text((x, y), text, font=f, fill=fill, stroke_width=7, stroke_fill=stroke)
    heart(d, int(x - 32), int(y + line_h(f) * 0.55), 15, pal["accent"])
    return y + line_h(f)


def slide_cta(item, pal, cfg):
    scenes = scene_paths(item)
    if scenes and not item["cta"].get("lines"):
        return slide_cta_scene(item, pal, cfg, scenes[-1])
    img = stage(item, pal, item["id"] * 97, blur=16, veil=0.45)
    header(img, pal, cfg)
    d = ImageDraw.Draw(img)
    custom = item["cta"].get("lines")
    y = 300
    if not custom:
        y = signature(d, cfg, pal, 228) + 22
    cards = item.get("cards", [])[:3]
    if cards and not custom:  # row of mini polaroids
        n, size = len(cards), 230
        for i, c in enumerate(cards):
            pol = polaroid(product_image(c, size, size, pal, item["id"] * 13 + i), "", pal, angle=(-6, 4, -3)[i])
            x = CENTER_X + int((i - (n - 1) / 2) * 250) - pol.width // 2
            shadowed_paste(img, pol, x, y + (30 if i == 1 else 0))
        y += 380
    d = ImageDraw.Draw(img)
    if custom:
        y = 520
        for i, (text, size) in enumerate(custom):
            if i == 1:
                y = pill(d, clean(text), font(size), CENTER_X, y, pal["accent"], (255, 255, 255), 50, 14) + 40
            else:
                y = draw_lines(d, [clean(text)], font(size, "Bold"), y, pal["ink"]) + 20
        return img
    y = draw_lines(d, ["Links chahiye?"], font(70), y, pal["ink"], stroke=6, stroke_fill=(255, 255, 255))
    y = draw_lines(d, ["Comment karo"], font(54, "Bold"), y, pal["ink"]) + 10
    y = pill(d, item["cta"]["keyword"].upper(), font(124), CENTER_X, y, pal["accent"], (255, 255, 255), 60, 16) + 30
    f = font(52, "Bold")
    t = "DM mein bhej dungi"
    w = d.textlength(t, font=f)
    d.text((CENTER_X - w / 2, y), t, font=f, fill=pal["ink"])
    heart(d, int(CENTER_X + w / 2 + 34), y + 36, 18, pal["accent"])
    y += line_h(f) + 10
    draw_lines(d, [f"ya bio mein #{item['id']}"], font(48, "Bold"), y, pal["accent"])
    return img


# --- captions ------------------------------------------------------------------
def caption_chunks(words, max_words=3, max_chars=18):
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(x["text"] for x in cur + [w])) > max_chars):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def caption_png(chunk, active, pal, path):
    img = Image.new("RGBA", (W, CAP_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    texts = [w["text"] for w in chunk]
    size = 78
    while size > 44:
        f = font(size)
        space = d.textlength(" ", font=f)
        total = sum(d.textlength(t, font=f) for t in texts) + space * (len(texts) - 1)
        if total <= TEXT_W - 40:
            break
        size -= 4
    x = CENTER_X - total / 2
    y = (CAP_H - line_h(f)) / 2
    d.rounded_rectangle((x - 30, y - 6, x + total + 30, y + line_h(f) + 2), 40, fill=(255, 255, 255, 235))
    for i, t in enumerate(texts):
        color = pal["accent"] if i == active else pal["ink"]
        d.text((x, y), t, font=f, fill=color)
        x += d.textlength(t, font=f) + space
    img.save(path)


def caption_events(words, total, pal, tmp, prefix):
    """-> list of (png path, start, end)."""
    events = []
    chunks = caption_chunks(words)
    for ci, chunk in enumerate(chunks):
        chunk_end = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else total
        for wi, w in enumerate(chunk):
            start = w["start"] if (ci or wi) else 0.0
            end = chunk[wi + 1]["start"] if wi + 1 < len(chunk) else chunk_end
            p = tmp / f"{prefix}_c{ci}_{wi}.png"
            caption_png(chunk, wi, pal, p)
            events.append((p, start, max(end, start + 0.05)))
    return events


async def tts(text, out, voice, rate):
    words = []
    with open(out, "wb") as fh:
        async for ch in edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary").stream():
            if ch["type"] == "audio":
                fh.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                t = ch["text"].strip(" ।.,!?")
                if t:
                    words.append({"text": t, "start": ch["offset"] / 1e7, "end": (ch["offset"] + ch["duration"]) / 1e7})
    return words


def build_segments(item, cfg=None):
    cfg = cfg or {}
    segs = [("hook", item["hook"]["vo"])]
    for i, c in enumerate(item["cards"]):
        segs.append((("card", i), c["vo"]))
    kw = item["cta"]["keyword"]
    vo = item["cta"].get("vo")
    if not vo:  # default CTA ends with Anaya's signature line (same words every Reel = recognisable)
        vo = f"Comment करो {kw}, link DM में भेज दूँगी। {cfg.get('catchphrase_vo', '')}".strip()
    segs.append(("cta", vo))
    return segs


def render(item, out_path, cfg=None):
    cfg = cfg or load_config()
    pal = PALETTES[item["id"] % len(PALETTES)]
    ff = ffmpeg_exe()
    voice = cfg.get("voice", "hi-IN-SwaraNeural")
    rate = item.get("voice_rate") or (cfg.get("haul_voice_rate", "+32%") if is_haul(item) else cfg.get("voice_rate", "+22%"))
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        seg_files = []
        for n, (kind, vo) in enumerate(build_segments(item, cfg)):
            if kind == "hook":
                img = slide_hook(item, pal, cfg)
            elif kind == "cta":
                img = slide_cta(item, pal, cfg)
            else:
                img = slide_card(item, kind[1], pal, cfg)
            png, mp3, mp4 = tmp / f"s{n}.png", tmp / f"s{n}.mp3", tmp / f"s{n}.mp4"
            img.save(png)
            words = asyncio.run(tts(vo, mp3, voice, rate))
            haul = is_haul(item)
            dur = max(media_duration(mp3) + (0.2 if haul else 0.35), 1.8 if haul else 2.4)
            frames = int(dur * FPS) + 1
            if haul:  # hard cut + slow push-in on every item, like a try-on haul reel
                zoom = "min(zoom+0.0012,1.08)"
            else:
                zoom = "min(zoom+0.0004,1.04)" if n % 2 == 0 else "if(eq(on,0),1.04,max(zoom-0.0004,1))"
            caps = caption_events(words, dur, pal, tmp, f"s{n}")
            inputs, chain = ["-i", str(png), "-i", str(mp3)], []
            last = "base"
            chain.append(f"[0:v]scale=2160:3840,zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                         f":d={frames}:s={W}x{H}:fps={FPS}[base]")
            for k, (cp, a, b) in enumerate(caps):
                inputs += ["-i", str(cp)]
                chain.append(f"[{last}][{k + 2}:v]overlay=0:{CAP_Y}:enable='between(t,{a:.3f},{b:.3f})'[v{k}]")
                last = f"v{k}"
            chain.append(f"[{last}]format=yuv420p[v]")
            chain.append("[1:a]apad,aresample=44100[a]")
            run([ff, "-y", *inputs, "-filter_complex", ";".join(chain), "-map", "[v]", "-map", "[a]",
                 "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
                 "-c:a", "aac", "-b:a", "128k", "-ac", "2", str(mp4)])
            seg_files.append(mp4)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in seg_files), encoding="utf-8")
        joined = tmp / "joined.mp4"
        run([ff, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
        music_dir = ROOT / "assets" / "music"
        music = sorted(music_dir.glob("*.mp3")) if music_dir.exists() else []
        if music:
            track = music[item["id"] % len(music)]
            run([ff, "-y", "-i", str(joined), "-stream_loop", "-1", "-i", str(track), "-filter_complex",
                 "[1:a]volume=0.10[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
                 "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                 "-movflags", "+faststart", str(out_path)])
        else:
            run([ff, "-y", "-i", str(joined), "-c", "copy", "-movflags", "+faststart", str(out_path)])
    return out_path


if __name__ == "__main__":
    import json

    from common import load_queue

    args = sys.argv[1:] or ["1"]
    queue = load_queue()
    for a in args:
        if a == "intro":
            item = json.loads((ROOT / "content" / "intro.json").read_text(encoding="utf-8"))
            name = "intro"
        else:
            item = next(x for x in queue if x["id"] == int(a))
            name = f"reel_{int(a):03d}"
        p = render(item, ROOT / "out" / f"{name}.mp4")
        print(f"rendered {p} ({media_duration(p):.1f}s)")
