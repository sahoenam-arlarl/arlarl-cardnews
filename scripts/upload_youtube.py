"""Upload one video to YouTube. Private unless --privacy says otherwise. Never prints a credential.

usage: upload_youtube.py FILE --title T [--description D] [--privacy private|unlisted|public] [--paid]
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request

p = argparse.ArgumentParser()
p.add_argument("file")
p.add_argument("--title", required=True)
p.add_argument("--description", default="")
p.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
p.add_argument("--paid", action="store_true", help="mark as containing paid promotion")
p.add_argument("--tags", default="", help="comma-separated search tags")
a = p.parse_args()


def call(req, what):
    try:
        return urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode(errors="replace")).get("error")
        except ValueError:
            err = None
        if isinstance(err, dict):
            err = [x.get("reason") for x in err.get("errors", [])] or err.get("status")
        sys.exit(f"{what} FAIL {e.code} {err}")


env = {k: os.environ[k].strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")}
token = json.load(call(urllib.request.Request("https://oauth2.googleapis.com/token", urllib.parse.urlencode({
    "client_id": env["YT_CLIENT_ID"], "client_secret": env["YT_CLIENT_SECRET"],
    "refresh_token": env["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()), "TOKEN"))["access_token"]

meta = {"snippet": {"title": a.title, "description": a.description, "categoryId": "26"},
        "status": {"privacyStatus": a.privacy, "selfDeclaredMadeForKids": False}}
if a.tags:
    meta["snippet"]["tags"] = [t.strip() for t in a.tags.split(",") if t.strip()]
parts = "snippet,status"
if a.paid:
    meta["paidProductPlacementDetails"] = {"hasPaidProductPlacement": True}
    parts += ",paidProductPlacementDetails"
size = os.path.getsize(a.file)
start = call(urllib.request.Request(
    f"https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part={parts}",
    data=json.dumps(meta).encode(),
    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
             "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)}), "START")
with open(a.file, "rb") as f:
    done = json.load(call(urllib.request.Request(start.headers["Location"], data=f, method="PUT", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "video/mp4", "Content-Length": str(size)}), "UPLOAD"))
print("UPLOADED id:", done["id"])
print("UPLOADED channel:", done["snippet"].get("channelTitle"))
print("UPLOADED privacy:", done["status"].get("privacyStatus"), "status:", done["status"].get("uploadStatus"))
