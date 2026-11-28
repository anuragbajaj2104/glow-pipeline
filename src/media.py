"""Product pictures for the Reel cards.

1. Pexels photo (free for commercial use) if PEXELS_API_KEY is set.
2. Otherwise a cute illustrated product (jar, tube, dropper...) drawn here.
No Amazon listing images are ever used (Amazon's rules forbid them on social media).
"""
import hashlib
import io
import json
import math
import os
import random

import requests
from PIL import Image, ImageDraw, ImageFilter

from common import ROOT

CACHE = ROOT / ".cache" / "pexels"

# Product word -> (Pexels search, illustration kind)
RULES = [
    (("sheet mask",), "sheet mask skincare", "sheet"),
    (("face wash", "cleanser", "face wash"), "face cleanser bottle skincare", "tube"),
    (("sunscreen", "spf"), "sunscreen bottle skincare", "tube"),
    (("heel", "foot cream", "hand cream"), "hand cream tube", "tube"),
    (("serum", "essence", "oil", "vitamin c", "niacinamide", "hyaluronic"), "serum dropper bottle", "dropper"),
    (("toner",), "toner bottle skincare", "pump"),
    (("lip", "bloss", "tint", "gloss"), "lip balm pink", "stick"),
    (("kajal", "eyeliner"), "eyeliner makeup", "stick"),
    (("setting spray", "spray"), "spray bottle cosmetics", "spray"),
    (("perfume",), "perfume bottle pink", "perfume"),
    (("hair mask", "hair"), "hair care products", "jar"),
    (("shampoo", "conditioner", "body wash", "lotion"), "body lotion bottle", "pump"),
    (("butter", "moistur", "cream", "ceramide"), "skincare cream jar", "jar"),
    (("gift", "kit", "set", "combo", "box"), "pink gift box", "box"),
    (("scrunch",), "scrunchies", "box"),
    (("socks",), "cozy socks", "box"),
    (("beard", "men", "grooming"), "men grooming products", "pump"),
    (("blotting", "pins", "makeup"), "makeup bag cosmetics", "box"),
]


def classify(card):
    text = f"{card.get('title', '')} {card.get('query', '')}".lower()
    for words, search, kind in RULES:
        if any(w in text for w in words):
            return card.get("image_query") or search, kind
    return card.get("image_query") or "skincare products pastel", "jar"


def _pexels(search, pick):
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    meta = CACHE / (hashlib.md5(search.encode()).hexdigest() + ".json")
    try:
        if meta.exists():
            photos = json.loads(meta.read_text())
        else:
            r = requests.get("https://api.pexels.com/v1/search", timeout=30,
                             headers={"Authorization": key},
                             params={"query": search, "per_page": 15, "orientation": "square"})
            r.raise_for_status()
            photos = [p["src"]["large"] for p in r.json().get("photos", [])]
            meta.write_text(json.dumps(photos))
        if not photos:
            return None
        url = photos[pick % len(photos)]
        f = CACHE / (hashlib.md5(url.encode()).hexdigest() + ".jpg")
        if not f.exists():
            img = requests.get(url, timeout=60)
            img.raise_for_status()
            f.write_bytes(img.content)
        return Image.open(io.BytesIO(f.read_bytes())).convert("RGB")
    except Exception as e:  # never let a photo problem stop posting
        print(f"Pexels failed for '{search}': {e}")
        return None


def cover(img, w, h):
    """Crop-to-fill."""
    s = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def heart(d, cx, cy, r, fill):
    d.ellipse((cx - r, cy - r, cx, cy), fill=fill)
    d.ellipse((cx, cy - r, cx + r, cy), fill=fill)
    d.polygon([(cx - r, cy - r * 0.45), (cx + r, cy - r * 0.45), (cx, cy + r * 0.95)], fill=fill)


def sparkle(d, cx, cy, r, fill):
    k = r * 0.28
    d.polygon([(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k),
               (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)], fill=fill)


def illustration(kind, w, h, pal, seed):
    """Cute flat product drawing on a pastel backdrop."""
    rnd = random.Random(seed)
    bg_top, bg_bot = pal["soft"], pal["bg2"]
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(bg_top[i] + (bg_bot[i] - bg_top[i]) * t) for i in range(3)))
    for _ in range(7):
        sparkle(d, rnd.randint(20, w - 20), rnd.randint(20, h - 20), rnd.randint(10, 22), (255, 255, 255))
    body, cap, label = pal["accent"], pal["ink"], (255, 255, 255)
    cx, base = w // 2, int(h * 0.86)
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((cx - 150, base - 18, cx + 150, base + 18), fill=(0, 0, 0, 50))
    img.paste(sh.filter(ImageFilter.GaussianBlur(8)), (0, 0), sh.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(img)
    if kind == "jar":
        d.rounded_rectangle((cx - 140, base - 190, cx + 140, base), 40, fill=body)
        d.rounded_rectangle((cx - 150, base - 260, cx + 150, base - 180), 26, fill=cap)
        d.rounded_rectangle((cx - 95, base - 140, cx + 95, base - 50), 22, fill=label)
        heart(d, cx, base - 100, 22, body)
    elif kind == "tube":
        d.polygon([(cx - 95, base - 330), (cx + 95, base - 330), (cx + 70, base - 60), (cx - 70, base - 60)], fill=body)
        d.rounded_rectangle((cx - 100, base - 345, cx + 100, base - 315), 10, fill=body)
        d.rounded_rectangle((cx - 55, base - 60, cx + 55, base), 14, fill=cap)
        d.rounded_rectangle((cx - 60, base - 250, cx + 60, base - 150), 20, fill=label)
        heart(d, cx, base - 205, 22, body)
    elif kind == "dropper":
        d.rounded_rectangle((cx - 85, base - 220, cx + 85, base), 34, fill=body)
        d.rounded_rectangle((cx - 45, base - 270, cx + 45, base - 215), 10, fill=cap)
        d.rounded_rectangle((cx - 28, base - 350, cx + 28, base - 265), 26, fill=cap)
        d.rounded_rectangle((cx - 60, base - 160, cx + 60, base - 60), 20, fill=label)
        sparkle(d, cx, base - 110, 26, body)
    elif kind == "stick":
        d.rounded_rectangle((cx - 55, base - 250, cx + 55, base), 26, fill=body)
        d.rounded_rectangle((cx - 45, base - 330, cx + 45, base - 240), 22, fill=cap)
        heart(d, cx, base - 130, 26, label)
    elif kind == "spray":
        d.rounded_rectangle((cx - 80, base - 260, cx + 80, base), 30, fill=body)
        d.rounded_rectangle((cx - 30, base - 310, cx + 30, base - 255), 8, fill=cap)
        d.rounded_rectangle((cx - 50, base - 345, cx + 40, base - 305), 10, fill=cap)
        for i in range(3):
            d.ellipse((cx + 70 + i * 22, base - 345 - i * 10, cx + 82 + i * 22, base - 333 - i * 10), fill=body)
        sparkle(d, cx, base - 130, 28, label)
    elif kind == "pump":
        d.rounded_rectangle((cx - 95, base - 280, cx + 95, base), 36, fill=body)
        d.rectangle((cx - 14, base - 340, cx + 14, base - 278), fill=cap)
        d.rounded_rectangle((cx - 14, base - 360, cx + 70, base - 330), 10, fill=cap)
        d.rounded_rectangle((cx - 65, base - 190, cx + 65, base - 80), 22, fill=label)
        heart(d, cx, base - 135, 24, body)
    elif kind == "perfume":
        d.rounded_rectangle((cx - 110, base - 220, cx + 110, base), 50, fill=body)
        d.rounded_rectangle((cx - 40, base - 280, cx + 40, base - 215), 12, fill=cap)
        d.ellipse((cx - 55, base - 150, cx + 55, base - 40), fill=label)
        heart(d, cx, base - 95, 24, body)
    elif kind == "sheet":
        d.rounded_rectangle((cx - 120, base - 330, cx + 120, base), 30, fill=body)
        d.ellipse((cx - 80, base - 280, cx + 80, base - 60), fill=label)
        for ex in (-35, 35):
            d.ellipse((cx + ex - 16, base - 200, cx + ex + 16, base - 180), fill=body)
        d.arc((cx - 30, base - 160, cx + 30, base - 120), 20, 160, fill=body, width=8)
    else:  # box
        d.rounded_rectangle((cx - 150, base - 220, cx + 150, base), 24, fill=body)
        d.rounded_rectangle((cx - 165, base - 270, cx + 165, base - 205), 18, fill=cap)
        d.rectangle((cx - 18, base - 270, cx + 18, base), fill=label)
        d.ellipse((cx - 80, base - 330, cx - 5, base - 262), outline=label, width=16)
        d.ellipse((cx + 5, base - 330, cx + 80, base - 262), outline=label, width=16)
    return img


def product_image(card, w, h, pal, seed):
    search, kind = classify(card)
    photo = _pexels(search, seed)
    return cover(photo, w, h) if photo else illustration(kind, w, h, pal, seed)
