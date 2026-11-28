import json
import pathlib
from urllib.parse import quote_plus

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "content" / "queue.json"
CONFIG = ROOT / "config.json"

AMAZON_DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."


def load_json(path, default=None):
    path = pathlib.Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_config():
    return load_json(CONFIG, {})


def load_queue():
    return load_json(QUEUE, [])


def save_queue(queue):
    save_json(QUEUE, queue)


def card_url(card, cfg):
    """Amazon.in link with the Associates tag. Uses a product URL if the card has one,
    otherwise an Amazon search link (which still earns on whatever the buyer purchases)."""
    tag = cfg.get("amazon_tag", "").strip()
    if card.get("url"):
        url = card["url"]
        if tag and "tag=" not in url:
            url += ("&" if "?" in url else "?") + f"tag={tag}"
        return url
    url = f"https://www.amazon.in/s?k={quote_plus(card['query'])}"
    return url + (f"&tag={tag}" if tag else "")


def caption(item, cfg):
    kw = item["cta"]["keyword"].upper()
    tags = " ".join(item.get("hashtags", []))
    return (
        f"#Ad | Affiliate link\n"
        f"{item['hook']['text']}\n\n"
        f"{item.get('caption_body', '').strip()}\n\n"
        f"Link: #{item['id']} in bio, ya comment {kw} karo, DM mein bhej dungi.\n"
        f"{cfg.get('catchphrase', '')}\n\n"
        f"I earn a small commission at no extra cost to you. "
        f"{'Anaya is an AI-generated persona; she does not use the products.' if item.get('scenes') else 'Voiceover: AI.'}\n"
        f"{AMAZON_DISCLOSURE}\n\n"
        f"{tags}"
    ).strip()


def dm_text(item, cfg):
    lines = ["Hiii! Ye rahe aapke links \U0001F49B", ""]
    for c in item["cards"]:
        lines.append(f"• {c['title']}: {card_url(c, cfg)}")
    pages = cfg.get("pages_url", "").rstrip("/")
    if pages:
        lines += ["", f"Saare picks ek jagah: {pages}/#r{item['id']}"]
    lines += ["", "(Affiliate links: mujhe chhota commission milta hai, aapko koi extra cost nahi.)"]
    text = "\n".join(lines)
    if len(text) > 990 and pages:  # Instagram DM limit is 1000 characters
        text = (f"Hiii! Ye rahe aapke links \U0001F49B\n{pages}/#r{item['id']}\n\n"
                "(Affiliate links: mujhe chhota commission milta hai, aapko koi extra cost nahi.)")
    return text
