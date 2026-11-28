"""Checks the saved IG_ACCESS_TOKEN and prints the Page / Instagram account IDs it can reach.
Never prints the token itself."""
import os
import sys

import requests

from common import load_config

V = load_config().get("graph_version", "v26.0")
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
if not TOKEN:
    sys.exit("IG_ACCESS_TOKEN secret is empty")


def get(path, **params):
    params["access_token"] = TOKEN
    r = requests.get(f"https://graph.facebook.com/{V}/{path}", params=params, timeout=60)
    return r.json()


print("me:", get("me", fields="id,name"))
perms = get("me/permissions")
print("granted:", sorted(p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"),
      perms.get("error", ""))
pages = get("me/accounts", fields="id,name,instagram_business_account{id,username,name,biography,website,followers_count,media_count,profile_picture_url}")
print("pages:", pages)
for p in pages.get("data", []):
    ig = p.get("instagram_business_account")
    if ig:
        print(f"FOUND page_id={p['id']} ig_user_id={ig['id']} username={ig.get('username')}")
        print("publish limit:", get(f"{ig['id']}/content_publishing_limit", fields="quota_usage,config"))
        print("recent media:", get(f"{ig['id']}/media", fields="id,media_type,timestamp", limit=3))
