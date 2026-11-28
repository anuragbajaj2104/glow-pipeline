"""Render and publish the next queued Reel.

Env:
  IG_ACCESS_TOKEN  long-lived Instagram token (GitHub secret)
  DRY_RUN=1        render only, don't publish
  TRIAL=1          publish as a Trial Reel (shown to non-followers first)
  REEL_ID=n        post this specific Reel instead of the next one
"""
import datetime as dt
import os
import sys

from build_linkpage import build as build_linkpage
from common import ROOT, caption, load_config, load_queue, save_queue
from render import render


def main():
    cfg = load_config()
    queue = load_queue()
    want = os.environ.get("REEL_ID", "").strip()
    pending = [x for x in queue if x["status"] in ("queued", "publishing") and (not want or str(x["id"]) == want)]
    if not pending:
        print("Queue is empty: nothing to post. Add next week's Reels to content/queue.json.")
        return 0
    item = pending[0]
    video = render(item, ROOT / "out" / f"reel_{item['id']:03d}.mp4", cfg)
    cap = caption(item, cfg)
    print(f"Rendered Reel #{item['id']}: {video}\n--- caption ---\n{cap}\n---------------")

    dry = os.environ.get("DRY_RUN") == "1"
    if not dry and not cfg.get("amazon_tag"):
        print("amazon_tag is empty in config.json, so links would not earn. Rendering only.")
        dry = True
    if not dry and not os.environ.get("IG_ACCESS_TOKEN"):
        print("IG_ACCESS_TOKEN not set. Rendering only.")
        dry = True
    if dry:
        return 0

    from instagram import Instagram

    # Put the Reel on the link page before it goes live, so "#N in bio" already works.
    item["status"] = "publishing"
    save_queue(queue)
    build_linkpage()
    try:
        ig = Instagram()
        media_id, permalink = ig.publish_reel(video, cap, trial=os.environ.get("TRIAL") == "1")
    except Exception:
        item["status"] = "queued"  # retry on the next run
        save_queue(queue)
        build_linkpage()
        raise
    item.update(status="posted", media_id=media_id, permalink=permalink,
                posted_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    save_queue(queue)
    build_linkpage()
    print(f"Published Reel #{item['id']}: {permalink}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
