"""YouTube upload via the plain REST API (OAuth refresh-token flow). No Google client library needed."""
import json
import os
import time

import requests

from .common import log

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = ("https://www.googleapis.com/upload/youtube/v3/videos"
              "?uploadType=resumable&part=snippet,status")


def build_metadata(script, cfg):
    title = script["title"].strip()
    if "#shorts" not in title.lower():
        title = f"{title[:88]} #Shorts"
    desc = (script["description"].strip() + "\n\n"
            f"{cfg['channel']['name']}: original animated learning shorts for ages 4-6. "
            "Voice and visuals are AI-generated.\n\n#Shorts #KidsLearning #Preschool")
    tags, total = [], 0
    for tg in list(script.get("tags", [])) + ["kids learning", "preschool", "shorts", "toddler"]:
        tg = str(tg).strip()[:30]
        if tg and tg.lower() not in [x.lower() for x in tags] and total + len(tg) < 450:
            tags.append(tg)
            total += len(tg) + 1
    return {
        "snippet": {"title": title, "description": desc, "tags": tags,
                    "categoryId": str(cfg["channel"]["category_id"]), "defaultLanguage": "en",
                    "defaultAudioLanguage": "en"},
        "status": {"privacyStatus": cfg["publish"]["privacy"],
                   "selfDeclaredMadeForKids": bool(cfg["channel"]["made_for_kids"]),
                   "containsSyntheticMedia": bool(cfg["channel"]["synthetic_disclosure"]),
                   "embeddable": True, "publicStatsViewable": True},
    }


def access_token():
    need = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        raise RuntimeError("missing environment variables: " + ", ".join(missing))
    r = requests.post(TOKEN_URL, timeout=30, data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise RuntimeError(f"token refresh failed ({r.status_code}): {r.text[:200]}")
    return r.json()["access_token"]


def upload(path, meta):
    token = access_token()
    size = os.path.getsize(path)
    last = None
    for attempt in range(3):
        try:
            init = requests.post(UPLOAD_URL, timeout=60, data=json.dumps(meta), headers={
                "Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
            init.raise_for_status()
            with open(path, "rb") as f:
                r = requests.put(init.headers["Location"], data=f, timeout=900, headers={
                    "Content-Length": str(size), "Content-Type": "video/mp4"})
            r.raise_for_status()
            res = r.json()
            log.info("uploaded video id=%s privacy=%s", res.get("id"), meta["status"]["privacyStatus"])
            return res
        except Exception as e:  # noqa: BLE001
            last = e
            log.warning("upload attempt %d failed: %s", attempt + 1, e)
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"upload failed: {last}")
