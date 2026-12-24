"""Publish every posts/<date>/ folder that has caption.txt and no posted.json."""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

IG = "17841463083792290"
API = "https://graph.facebook.com/v26.0"
TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()
RAW = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}"

def call(path, **params):
    data = urllib.parse.urlencode(params).encode() if params else None
    req = urllib.request.Request(f"{API}/{path}", data=data, headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        sys.exit(f"{path}: {e.code} {e.read().decode(errors='replace').replace(TOKEN, '***')[:500]}")

def wait(container):
    for _ in range(30):
        status = call(f"{container}?fields=status_code")["status_code"]
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"container {container}: {status}")
        time.sleep(10)
    sys.exit(f"container {container}: timeout")

for folder in sorted(Path("posts").glob("*")):
    caption, done = folder / "caption.txt", folder / "posted.json"
    if not caption.exists() or done.exists():
        continue
    images = sorted(folder.glob("card*.jpg"))
    if not 2 <= len(images) <= 10:
        sys.exit(f"{folder}: need 2-10 images, found {len(images)}")
    children = [call(f"{IG}/media", image_url=f"{RAW}/{p.as_posix()}", is_carousel_item="true")["id"] for p in images]
    for c in children:
        wait(c)
    parent = call(f"{IG}/media", media_type="CAROUSEL", children=",".join(children), caption=caption.read_text())["id"]
    wait(parent)
    media = call(f"{IG}/media_publish", creation_id=parent)
    done.write_text(json.dumps(media))
    print("published", folder, media)
