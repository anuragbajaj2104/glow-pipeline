"""Build docs/index.html: the numbered link-in-bio page (served free by GitHub Pages)."""
import html

from common import AMAZON_DISCLOSURE, ROOT, card_url, load_config, load_queue

LIVE = ("posted", "publishing")


def build():
    cfg = load_config()
    items = sorted((x for x in load_queue() if x.get("status") in LIVE), key=lambda x: -x["id"])
    brand = html.escape(cfg.get("brand_name", "Glow Under 499"))
    handle = html.escape(cfg.get("handle", ""))
    sections = []
    for it in items:
        links = "".join(
            f'<a class="btn" href="{html.escape(card_url(c, cfg))}" target="_blank" rel="sponsored noopener">'
            f'<span>{html.escape(c["title"])}</span><small>{html.escape(c.get("sub", ""))}</small></a>'
            for c in it["cards"])
        sections.append(
            f'<section id="r{it["id"]}" data-n="{it["id"]}"><h2><b>#{it["id"]}</b> '
            f'{html.escape(it["hook"]["text"])}</h2>{links}</section>')
    body = "\n".join(sections) or '<p class="empty">First picks coming soon ✨</p>'
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{brand}: Shop the Reels</title>
<meta name="description" content="Budget skincare and beauty finds from {handle}. Affiliate links.">
<style>
:root{{--bg:#fff5f8;--card:#fff;--ink:#4a122c;--muted:#7a5566;--accent:#d6336c;--line:#f5d3df}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1d1016;--card:#2a1720;--ink:#ffe3ee;--muted:#c79aad;--accent:#ff6b9d;--line:#3d2430}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:560px;margin:0 auto;padding:20px 16px 48px}}
header{{text-align:center;margin-bottom:12px}}h1{{font-size:1.5rem;margin:.2em 0}}
.note{{font-size:.8rem;color:var(--muted);background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:12px 0}}
input{{width:100%;padding:12px 14px;border-radius:12px;border:1px solid var(--line);background:var(--card);color:var(--ink);font-size:1rem;margin:8px 0 16px}}
section{{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px;margin:0 0 14px}}
h2{{font-size:1.02rem;margin:0 0 10px}}h2 b{{color:var(--accent)}}
.btn{{display:block;text-decoration:none;color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:8px 0}}
.btn span{{display:block;font-weight:600}}.btn small{{color:var(--muted)}}.btn:active{{transform:scale(.99)}}
section:target{{outline:3px solid var(--accent)}}.empty{{text-align:center;color:var(--muted)}}
</style></head><body><main>
<header><h1>{brand}</h1><div>{handle}</div></header>
<div class="note">#Ad | These are affiliate links: I earn a small commission at no extra cost to you. {AMAZON_DISCLOSURE} Prices change, so always check the price on Amazon. Anaya is our AI glow guide: the voiceovers in our Reels are AI-generated.</div>
<input id="q" type="search" inputmode="numeric" placeholder="Reel number (e.g. 12) ya product" aria-label="Search">
{body}
</main><script>
const q=document.getElementById('q');q.addEventListener('input',()=>{{const v=q.value.trim().toLowerCase();
document.querySelectorAll('section').forEach(s=>{{s.style.display=!v||s.dataset.n===v||s.textContent.toLowerCase().includes(v)?'':'none'}})}});
</script></body></html>
"""
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    (ROOT / "docs" / ".nojekyll").write_text("", encoding="utf-8")
    return out


if __name__ == "__main__":
    print(build())
