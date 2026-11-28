"""Render one Reel (1080x1920 MP4) from a queue item.

Each Reel is a sequence of slides (hook, product cards, CTA). Every slide has
its own Hinglish voiceover from Edge TTS and a slow zoom. The ASCI disclosure
label ("Ad - Affiliate - AI voiceover") is drawn on every slide.
"""
import asyncio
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

W, H = 1080, 1920
FPS = 30
# Instagram puts buttons on the right and the caption at the bottom.
LEFT, RIGHT_SAFE, TOP_SAFE, BOTTOM_SAFE = 80, 170, 110, 1480
TEXT_W = W - LEFT - RIGHT_SAFE
CENTER_X = LEFT + TEXT_W // 2

FONTS = ROOT / "assets" / "fonts"
DISCLOSURE = "Ad  •  Affiliate  •  AI voiceover"

# (gradient top, gradient bottom, ink, accent, accent-ink)
PALETTES = [
    ((255, 228, 236), (255, 196, 214), (74, 18, 44), (214, 51, 108), (255, 255, 255)),
    ((255, 240, 225), (255, 212, 186), (74, 36, 16), (230, 110, 60), (255, 255, 255)),
    ((236, 232, 255), (210, 200, 255), (40, 28, 90), (110, 80, 220), (255, 255, 255)),
    ((226, 247, 240), (190, 233, 218), (18, 66, 54), (24, 140, 110), (255, 255, 255)),
    ((255, 246, 214), (255, 228, 160), (80, 54, 8), (200, 140, 20), (255, 255, 255)),
    ((250, 230, 250), (236, 200, 240), (70, 20, 80), (170, 60, 190), (255, 255, 255)),
]


def font(weight, size):
    return ImageFont.truetype(str(FONTS / f"Poppins-{weight}.ttf"), size)


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(map(str, cmd))}\n{proc.stderr[-2500:]}")
    return proc


def media_duration(path):
    proc = subprocess.run([ffmpeg_exe(), "-i", str(path)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", proc.stderr)
    if not m:
        raise RuntimeError(f"could not read duration of {path}")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


# Emoji can't be drawn with Poppins, so strip anything outside the Latin/punctuation ranges.
_DRAWABLE = re.compile(r"[^\u0000-ɏ‐-›₹]")


def clean(text):
    return re.sub(r"\s+", " ", _DRAWABLE.sub("", text)).strip()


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


def fit(draw, text, weight, max_size, min_size, max_w, max_lines):
    size = max_size
    while size >= min_size:
        fnt = font(weight, size)
        lines = wrap(draw, text, fnt, max_w)
        if len(lines) <= max_lines and all(draw.textlength(l, font=fnt) <= max_w for l in lines):
            return fnt, lines
        size -= 4
    fnt = font(weight, min_size)
    return fnt, wrap(draw, text, fnt, max_w)[:max_lines]


def draw_lines(draw, lines, fnt, y, fill, line_gap=1.12):
    asc, desc = fnt.getmetrics()
    step = int((asc + desc) * line_gap)
    for line in lines:
        w = draw.textlength(line, font=fnt)
        draw.text((CENTER_X - w / 2, y), line, font=fnt, fill=fill)
        y += step
    return y


def pill(draw, text, fnt, cx, y, bg, fg, pad_x=34, pad_y=16):
    w = draw.textlength(text, font=fnt)
    asc, desc = fnt.getmetrics()
    h = asc + desc
    box = (cx - w / 2 - pad_x, y, cx + w / 2 + pad_x, y + h + 2 * pad_y)
    draw.rounded_rectangle(box, radius=(h + 2 * pad_y) // 2, fill=bg)
    draw.text((cx - w / 2, y + pad_y), text, font=fnt, fill=fg)
    return box[3]


def background(pal, seed):
    top, bottom = pal[0], pal[1]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    # Soft decorative blobs.
    rnd = random.Random(seed)
    blobs = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blobs)
    for _ in range(5):
        r = rnd.randint(160, 380)
        x, y = rnd.randint(-100, W + 100), rnd.randint(-100, H + 100)
        bd.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(50, 110)))
    blobs = blobs.filter(ImageFilter.GaussianBlur(60))
    img.paste(blobs, (0, 0), blobs)
    return img


def card_panel(img, box):
    """White rounded panel with a soft shadow."""
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((box[0], box[1] + 14, box[2], box[3] + 14), 48, fill=(0, 0, 0, 45))
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    img.paste(shadow, (0, 0), shadow)
    ImageDraw.Draw(img).rounded_rectangle(box, 48, fill=(255, 255, 255))


def header(draw, pal, cfg):
    small = font("SemiBold", 32)
    pill(draw, DISCLOSURE, small, CENTER_X, TOP_SAFE, (255, 255, 255), pal[2], pad_x=28, pad_y=12)
    handle = cfg.get("handle", "")
    if handle:
        f = font("Medium", 34)
        w = draw.textlength(handle, font=f)
        draw.text((CENTER_X - w / 2, TOP_SAFE + 86), handle, font=f, fill=pal[2])


def slide_hook(item, pal, cfg):
    img = background(pal, item["id"])
    d = ImageDraw.Draw(img)
    header(d, pal, cfg)
    kicker = clean(item.get("kicker", ""))
    y = 520
    if kicker:
        y = pill(d, kicker.upper(), font("Bold", 40), CENTER_X, y, pal[3], pal[4]) + 50
    fnt, lines = fit(d, clean(item["hook"]["text"]), "Bold", 118, 64, TEXT_W, 5)
    draw_lines(d, lines, fnt, y, pal[2], 1.08)
    return img


def slide_card(item, idx, total, pal, cfg):
    card = item["cards"][idx]
    img = background(pal, item["id"] * 31 + idx)
    d = ImageDraw.Draw(img)
    header(d, pal, cfg)
    inner = TEXT_W - 80
    fnt, lines = fit(d, clean(card["title"]), "Bold", 96, 56, inner, 3)
    f2, l2 = fit(d, clean(card.get("sub", "")), "Medium", 54, 40, inner, 3) if card.get("sub") else (None, [])
    f3 = font("SemiBold", 40)
    lh = lambda f, k: int(sum(f.getmetrics()) * k)  # noqa: E731
    # Measure, then centre the card around y=900 (well above the caption area).
    content_h = 90 + 50 + len(lines) * lh(fnt, 1.05) + 40 + (len(l2) * lh(f2, 1.15) + 50 if l2 else 0) + lh(f3, 1)
    top = max(330, 900 - (content_h + 140) // 2)
    box = (LEFT - 10, top, W - RIGHT_SAFE + 10, top + content_h + 140)
    card_panel(img, box)
    d = ImageDraw.Draw(img)
    y = pill(d, f"{idx + 1} / {total}", font("Bold", 40), CENTER_X, top + 70, pal[3], pal[4]) + 50
    y = draw_lines(d, lines, fnt, y, pal[2], 1.05) + 40
    if l2:
        y = draw_lines(d, l2, f2, y, (90, 90, 90), 1.15) + 50
    foot = clean(card.get("foot", "Check today's price"))  # "foot": "" hides it
    if foot:
        draw_lines(d, [foot], f3, y, pal[3])
    return img


def slide_cta(item, pal, cfg):
    img = background(pal, item["id"] * 97)
    d = ImageDraw.Draw(img)
    header(d, pal, cfg)
    custom = item["cta"].get("lines")
    if custom:  # e.g. the intro Reel: [["Follow karo", 72], ...]
        y = 600
        for i, (text, size) in enumerate(custom):
            if i == 1:
                y = pill(d, clean(text), font("Bold", size), CENTER_X, y, pal[3], pal[4], 50, 22) + 50
            else:
                y = draw_lines(d, [clean(text)], font("SemiBold", size), y, pal[2]) + 30
        return img
    f = font("SemiBold", 64)
    y = draw_lines(d, ["Links chahiye?"], f, 560, pal[2]) + 40
    y = draw_lines(d, ["Comment karo"], font("Medium", 56), y, pal[2]) + 30
    kw = item["cta"]["keyword"].upper()
    y = pill(d, kw, font("Bold", 120), CENTER_X, y, pal[3], pal[4], pad_x=60, pad_y=24) + 50
    y = draw_lines(d, ["DM mein bhej dungi"], font("Medium", 54), y, pal[2]) + 70
    draw_lines(d, [f"ya bio mein #{item['id']}"], font("SemiBold", 52), y, pal[3])
    return img


async def tts(text, out, voice, rate):
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def build_segments(item):
    """(slide-maker, voiceover text) pairs in play order."""
    segs = [("hook", item["hook"]["vo"])]
    for i, c in enumerate(item["cards"]):
        segs.append((("card", i), c["vo"]))
    kw = item["cta"]["keyword"]
    segs.append(("cta", item["cta"].get("vo") or
                 f"Comment करो {kw}, link DM में भेज दूँगी।"))
    return segs


def render(item, out_path, cfg=None):
    cfg = cfg or load_config()
    pal = PALETTES[item["id"] % len(PALETTES)]
    ff = ffmpeg_exe()
    voice, rate = cfg.get("voice", "hi-IN-SwaraNeural"), cfg.get("voice_rate", "+8%")
    out_path = pathlib.Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        seg_files = []
        for n, (kind, vo) in enumerate(build_segments(item)):
            if kind == "hook":
                img = slide_hook(item, pal, cfg)
            elif kind == "cta":
                img = slide_cta(item, pal, cfg)
            else:
                img = slide_card(item, kind[1], len(item["cards"]), pal, cfg)
            png, mp3, mp4 = tmp / f"s{n}.png", tmp / f"s{n}.mp3", tmp / f"s{n}.mp4"
            img.save(png)
            asyncio.run(tts(vo, mp3, voice, rate))
            # Give viewers at least ~2.4 s to read each slide, however short the voice line.
            dur = max(media_duration(mp3) + 0.35, 2.4)
            frames = int(dur * FPS) + 1
            zoom = "min(zoom+0.0004,1.04)" if n % 2 == 0 else "if(eq(on,0),1.04,max(zoom-0.0004,1))"
            run([ff, "-y", "-i", str(png), "-i", str(mp3), "-filter_complex",
                 f"[0:v]scale=2160:3840,zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                 f":d={frames}:s={W}x{H}:fps={FPS},format=yuv420p[v];[1:a]apad,aresample=44100[a]",
                 "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
                 "-c:a", "aac", "-b:a", "128k", "-ac", "2", str(mp4)])
            seg_files.append(mp4)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in seg_files), encoding="utf-8")
        joined = tmp / "joined.mp4"
        run([ff, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
        music = sorted((ROOT / "assets" / "music").glob("*.mp3")) if (ROOT / "assets" / "music").exists() else []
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
    from common import load_queue

    ids = [int(a) for a in sys.argv[1:]] or [1]
    queue = load_queue()
    for i in ids:
        item = next(x for x in queue if x["id"] == i)
        p = render(item, ROOT / "out" / f"reel_{i:03d}.mp4")
        print(f"rendered {p} ({media_duration(p):.1f}s)")
