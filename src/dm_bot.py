"""Comment keyword -> one DM with the links (Meta "private replies").

Runs hourly. For each Reel posted in the last 7 days, finds new comments that
contain the Reel's keyword and sends the commenter one DM with the links, plus a
short public reply so they know to check their inbox.
"""
import datetime as dt
import random
import re
import sys

from common import ROOT, dm_text, load_config, load_json, load_queue, save_json
from instagram import Instagram, InstagramError

STATE = ROOT / "state" / "dm_state.json"
MAX_PER_RUN = 150
PUBLIC_REPLIES = ["DM check karo \U0001F48C", "Bhej diya, inbox dekho ✨", "Link DM mein hai \U0001F49B",
                  "Sent! DM check karo \U0001F338"]


def main():
    cfg = load_config()
    state = load_json(STATE, {"replied": []})
    replied = set(state["replied"])
    ig = Instagram()
    try:
        me = ig.me()
    except InstagramError as e:
        if "API access blocked" in str(e):
            print("::error::Meta has blocked API access for this token/app (not a code bug). "
                  "Check developers.facebook.com (app 'Anaya Poster' status/alerts), the 'Anaya Bajaj' "
                  "Facebook account, and Business Support Home for restrictions. Details: " + str(e))
        raise
    now = dt.datetime.now(dt.timezone.utc)
    sent = 0
    for item in load_queue():
        if item.get("status") != "posted" or not item.get("media_id"):
            continue
        posted = dt.datetime.fromisoformat(item["posted_at"])
        if now - posted > dt.timedelta(days=7):
            continue
        kw = re.compile(rf"\b{re.escape(item['cta']['keyword'])}\b", re.I)
        try:
            comments = ig.comments(item["media_id"])
        except InstagramError as e:
            # Reel deleted/removed or not readable: skip it instead of failing the whole run.
            print(f"::warning::Skipping Reel #{item.get('id')} ({item.get('permalink', '')}): {e}")
            continue
        for c in comments:
            if c["id"] in replied or sent >= MAX_PER_RUN:
                continue
            if c.get("username") == me.get("username") or not kw.search(c.get("text", "")):
                continue
            try:
                ig.private_reply(c["id"], dm_text(item, cfg))
                sent += 1
                try:
                    ig.reply_to_comment(c["id"], random.choice(PUBLIC_REPLIES))
                except InstagramError as e:
                    print(f"public reply failed (DM was sent): {e}")
            except InstagramError as e:
                # Already messaged, comment deleted, or user blocks DMs: don't retry forever.
                print(f"DM failed for comment {c['id']}: {e}")
            replied.add(c["id"])
    state["replied"] = sorted(replied)[-20000:]
    save_json(STATE, state)
    print(f"Sent {sent} DM(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
