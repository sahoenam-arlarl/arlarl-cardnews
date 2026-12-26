"""Send one local video to Instagram as a Reel. Does NOT publish unless --publish is given.
The file goes straight to Meta, so it never needs a public address. Never prints the token.

usage: upload_reel.py FILE [--caption-file F] [--cover-ms N] [--publish]
"""
import argparse, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

IG = "17841463083792290"
API = "https://graph.facebook.com/v26.0"
TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()
p = argparse.ArgumentParser()
p.add_argument("file")
p.add_argument("--caption-file")
p.add_argument("--cover-ms", type=int, default=0)
p.add_argument("--publish", action="store_true")
a = p.parse_args()


def send(url, data=None, headers=None, what=""):
    req = urllib.request.Request(url, data=data, headers={"Authorization": f"OAuth {TOKEN}", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=600) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        sys.exit(f"{what} FAIL {e.code} {e.read().decode(errors='replace').replace(TOKEN, '***')[:400]}")


form = {"media_type": "REELS", "upload_type": "resumable", "share_to_feed": "true", "thumb_offset": a.cover_ms}
if a.caption_file:
    form["caption"] = Path(a.caption_file).read_text()
box = send(f"{API}/{IG}/media", urllib.parse.urlencode(form).encode(), what="CONTAINER")["id"]
print("CONTAINER OK")
size = os.path.getsize(a.file)
with open(a.file, "rb") as f:
    send(f"https://rupload.facebook.com/ig-api-upload/v26.0/{box}", f,
         {"offset": "0", "file_size": str(size), "Content-Length": str(size),
          "Content-Type": "application/octet-stream"}, "UPLOAD")
print("UPLOAD OK", size, "bytes")
for _ in range(60):
    st = send(f"{API}/{box}?fields=status_code,status", what="STATUS")
    if st["status_code"] != "IN_PROGRESS":
        break
    time.sleep(5)
print("PROCESSING", st["status_code"])
if st["status_code"] != "FINISHED":
    sys.exit(st.get("status", "not finished"))
if not a.publish:
    print("NOT PUBLISHED (check only)")
    sys.exit()
media = send(f"{API}/{IG}/media_publish", urllib.parse.urlencode({"creation_id": box}).encode(), what="PUBLISH")["id"]
print("PUBLISHED", send(f"{API}/{media}?fields=permalink", what="LINK").get("permalink"))
