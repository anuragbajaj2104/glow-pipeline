"""Minimal client for the official Instagram API.

Two token types are supported:
- System-user token from "API setup with Unified login" (never expires). Needs the
  Instagram account ID (config.json "ig_user_id" or env IG_USER_ID); uses graph.facebook.com.
- Instagram-login token (60 days). No account ID needed; uses graph.instagram.com.
"""
import os
import pathlib
import time

import requests

from common import load_config


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, token=None, version=None):
        self.token = token or os.environ.get("IG_ACCESS_TOKEN", "").strip()
        if not self.token:
            raise InstagramError("IG_ACCESS_TOKEN is not set")
        cfg = load_config()
        self.version = version or cfg.get("graph_version", "v26.0")
        self.ig_id = (os.environ.get("IG_USER_ID") or str(cfg.get("ig_user_id", ""))).strip()
        self.system_user = bool(self.ig_id)
        host = "graph.facebook.com" if self.system_user else "graph.instagram.com"
        self.base = f"https://{host}/{self.version}"
        self._me = None

    def _req(self, method, path, **kw):
        url = path if path.startswith("http") else f"{self.base}/{path.lstrip('/')}"
        params = kw.pop("params", {}) or {}
        params.setdefault("access_token", self.token)
        r = requests.request(method, url, params=params, timeout=120, **kw)
        try:
            data = r.json()
        except ValueError:
            data = {"raw": r.text[:500]}
        if r.status_code >= 400 or "error" in data:
            err = data.get("error", data)
            raise InstagramError(f"{method} {path} -> {r.status_code}: {err}")
        return data

    def me(self):
        if not self._me:
            if self.system_user:
                d = self._req("GET", self.ig_id, params={"fields": "id,username"})
                self._me = {"user_id": d["id"], "username": d.get("username")}
            else:
                self._me = self._req("GET", "me", params={"fields": "user_id,username"})
        return self._me

    @property
    def user_id(self):
        return self.ig_id or self.me()["user_id"]

    # Publishing --------------------------------------------------------------
    def publish_reel(self, video_path, caption, trial=False, share_to_feed=True):
        video_path = pathlib.Path(video_path)
        data = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
                "share_to_feed": "true" if share_to_feed else "false"}
        if trial:
            # Trial Reels are shown to non-followers first; graduate them manually in the app.
            data["trial_params"] = '{"graduation_strategy":"MANUAL"}'
        container = self._req("POST", f"{self.user_id}/media", data=data)
        cid = container["id"]
        upload_uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.version}/{cid}"
        size = video_path.stat().st_size
        with open(video_path, "rb") as fh:
            r = requests.post(upload_uri, data=fh, timeout=600, headers={
                "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(size)})
        if r.status_code >= 400:
            raise InstagramError(f"upload failed {r.status_code}: {r.text[:500]}")
        # Wait for Instagram to process the video.
        for _ in range(60):
            st = self._req("GET", cid, params={"fields": "status_code,status"})
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") in ("ERROR", "EXPIRED"):
                raise InstagramError(f"processing failed: {st}")
            time.sleep(10)
        else:
            raise InstagramError("processing timed out")
        pub = self._req("POST", f"{self.user_id}/media_publish", data={"creation_id": cid})
        media_id = pub["id"]
        info = self._req("GET", media_id, params={"fields": "permalink,timestamp"})
        return media_id, info.get("permalink", "")

    def publishing_limit(self):
        return self._req("GET", f"{self.user_id}/content_publishing_limit",
                         params={"fields": "quota_usage,config"})

    # Comments and DMs ----------------------------------------------------------
    def comments(self, media_id):
        out, path = [], f"{media_id}/comments"
        params = {"fields": "id,text,username,timestamp,from", "limit": 50}
        while path:
            data = self._req("GET", path, params=params)
            out.extend(data.get("data", []))
            path = data.get("paging", {}).get("next")
            params = {}  # the "next" URL already carries its query string
        return out

    def private_reply(self, comment_id, text):
        """Send one DM to the person who wrote this comment (allowed within 7 days of the comment)."""
        body = {"recipient": {"comment_id": comment_id}, "message": {"text": text}}
        try:
            return self._req("POST", f"{self.user_id}/messages", json=body)
        except InstagramError:
            # Facebook-login style setups send Instagram DMs through the linked Facebook Page.
            page = str(load_config().get("fb_page_id", "")).strip()
            if not page:
                raise
            return self._req("POST", f"{page}/messages", json=body)

    def reply_to_comment(self, comment_id, text):
        return self._req("POST", f"{comment_id}/replies", data={"message": text})

    def refresh_token(self):
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": self.token}, timeout=60)
        data = r.json()
        if "access_token" not in data:
            raise InstagramError(f"refresh failed: {data}")
        return data["access_token"], data.get("expires_in")
