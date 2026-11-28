"""Is a Reel due right now? (standard library only, runs before any installs)

GitHub's scheduler often starts cron runs late or skips them, so post.yml checks
every 30 minutes and this script decides. A post is due when fewer Reels went out
today (IST) than the number of posting slots already passed, and the last post was
at least MIN_GAP ago. Missed slots are caught up later the same day, never more
than len(SLOTS) a day.

Prints go=1 or go=0 (and writes it to $GITHUB_OUTPUT when present).
"""
import datetime as dt
import os

from common import load_queue

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SLOTS = [(12, 30), (18, 30), (21, 30)]      # IST posting times (3 a day)
MIN_GAP = dt.timedelta(hours=2, minutes=30)  # spacing between catch-up posts
LAST_CALL = (23, 30)                          # no posts after this (IST)


def due(now=None):
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(IST)
    if (now.hour, now.minute) > LAST_CALL:
        return False, "too late in the day"
    queue = load_queue()
    if not any(x.get("status") in ("queued", "publishing") for x in queue):
        return False, "queue empty"
    times = [dt.datetime.fromisoformat(x["posted_at"]).astimezone(IST)
             for x in queue if x.get("status") == "posted" and x.get("posted_at")]
    today = [t for t in times if t.date() == now.date()]
    passed = sum((now.hour, now.minute) >= s for s in SLOTS)
    if len(today) >= passed:
        return False, f"{len(today)} posted today, {passed} slot(s) passed"
    if times and now - max(times) < MIN_GAP:
        return False, f"last post {max(times):%H:%M} IST, waiting for the gap"
    return True, f"{len(today)} posted today, {passed} slot(s) passed"


if __name__ == "__main__":
    go, why = due()
    print(f"go={int(go)} ({why})")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as fh:
            fh.write(f"go={int(go)}\n")
