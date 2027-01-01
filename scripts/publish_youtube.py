"""Publish waiting YouTube videos. Never prints a credential.

youtube/<slug>/ on main: meta.json {"title","privacy","paid"}, description.txt, thumb.jpg (optional)
branch yt/<slug>: the mp4 cut into parts video.mp4.00, .01 ... (each under 95 MB) and video.sha256
instagram.txt (optional): caption; the same vertical video is also posted as a Reel after YouTube succeeds
meta "not_before" (ISO time with offset) keeps a video waiting; the workflow cron picks it up after that time
A folder that already has uploaded.json is never uploaded again.
"""
import datetime, hashlib, json, os, re, subprocess, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from notify import send

run = lambda *c: subprocess.run(c, check=True, capture_output=True, text=True).stdout
failed = False
for meta_file in sorted(Path("youtube").glob("*/meta.json")):
    d = meta_file.parent
    if (d / "uploaded.json").exists() and (d / "retry-reel.txt").exists() and not (d / "hold-instagram.txt").exists():
        # YouTube is done but the Reel failed: one more try with the video now on the branch. The marker is removed first, so it never loops.
        (d / "retry-reel.txt").unlink()
        try:
            info = json.loads((d / "uploaded.json").read_text()); m = json.loads(meta_file.read_text()); branch = f"yt/{d.name}"
            if not info.get("instagram"):
                if run("git", "ls-remote", "origin", f"refs/heads/{branch}-reel").strip():
                    branch += "-reel"  # a smaller copy made for Instagram
                run("git", "fetch", "--depth", "1", "origin", branch)
                h = hashlib.sha256()
                with open("/tmp/reel.mp4", "wb") as out:
                    for p in sorted(p for p in run("git", "ls-tree", "--name-only", "FETCH_HEAD").split() if p.startswith("video.mp4.")):
                        data = subprocess.run(["git", "show", f"FETCH_HEAD:{p}"], check=True, capture_output=True).stdout
                        out.write(data); h.update(data)
                if h.hexdigest() != run("git", "show", "FETCH_HEAD:video.sha256").split()[0]:
                    raise RuntimeError("video parts do not match the checksum; nothing uploaded")
                mark = d / "hold-instagram.txt"
                mark.write_text("Reel upload started. Check Instagram before removing this file.\n")
                r = subprocess.run([sys.executable, "scripts/upload_reel.py", "/tmp/reel.mp4", "--caption-file", str(d / "instagram.txt"),
                                    "--cover-ms", str(m.get("cover_ms", 1800)), "--publish"], capture_output=True, text=True)
                print(r.stdout, r.stderr[-500:])
                got = re.search(r"PUBLISHED (\S+)", r.stdout)
                if got or re.search(r"(CONTAINER|UPLOAD|STATUS) FAIL", r.stderr): mark.unlink()
                if not got: raise RuntimeError("릴스 재시도 실패: " + r.stderr.strip()[-200:])
                info["instagram"] = got[1]; (d / "uploaded.json").write_text(json.dumps(info))
                subprocess.run(["git", "push", "origin", "--delete", branch, f"yt/{d.name}"], capture_output=True)
                print(send(f"✅ [알알] 릴스 업로드 완료\n{m['title']}\n{got[1]}") or "Telegram message sent")
        except Exception as x:
            failed = True
            print("FAILED", d.name, x)
            send(f"⚠️ [알알] 릴스 업로드 실패\n{d.name}\n{str(x)[:200]}")
        continue
    if (d / "uploaded.json").exists() or (d / "hold.txt").exists():
        continue
    try:
        m = json.loads(meta_file.read_text()); branch = f"yt/{d.name}"
        if m.get("not_before") and datetime.datetime.now(datetime.timezone.utc) < datetime.datetime.fromisoformat(m["not_before"]):
            print("SCHEDULED", d.name, m["not_before"]); continue
        run("git", "fetch", "--depth", "1", "origin", branch)
        parts = sorted(p for p in run("git", "ls-tree", "--name-only", "FETCH_HEAD").split() if p.startswith("video.mp4."))
        h = hashlib.sha256()
        with open("/tmp/video.mp4", "wb") as out:
            for p in parts:
                data = subprocess.run(["git", "show", f"FETCH_HEAD:{p}"], check=True, capture_output=True).stdout
                out.write(data); h.update(data)
        if h.hexdigest() != run("git", "show", "FETCH_HEAD:video.sha256").split()[0]:
            raise RuntimeError("video parts do not match the checksum; nothing uploaded")
        # From here on a retry could post twice, so leave a marker until the result is known
        (d / "hold.txt").write_text("Upload started. Check YouTube Studio before removing this file.\n")
        cmd = [sys.executable, "scripts/upload_youtube.py", "/tmp/video.mp4", "--title", m["title"],
               "--description", (d / "description.txt").read_text(), "--privacy", m.get("privacy", "private"), "--tags", ",".join(m.get("tags", []))]
        r = subprocess.run(cmd + (["--paid"] if m.get("paid") else []), capture_output=True, text=True)
        print(r.stdout, r.stderr[-500:])
        vid = re.search(r"UPLOADED id: (\S+)", r.stdout)
        if not vid:
            if re.search(r"(TOKEN|START) FAIL", r.stderr):
                (d / "hold.txt").unlink()
            raise RuntimeError("upload failed: " + r.stderr.strip()[-200:])
        url = "https://youtu.be/" + vid[1]
        (d / "uploaded.json").write_text(json.dumps({"id": vid[1], "url": url, "privacy": m.get("privacy", "private")}))
        (d / "hold.txt").unlink()
        if (d / "thumb.jpg").exists():
            try:
                e = {k: os.environ[k].strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")}
                tok = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", urllib.parse.urlencode({
                    "client_id": e["YT_CLIENT_ID"], "client_secret": e["YT_CLIENT_SECRET"],
                    "refresh_token": e["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode(), 30))["access_token"]
                urllib.request.urlopen(urllib.request.Request(
                    f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid[1]}&uploadType=media",
                    data=(d / "thumb.jpg").read_bytes(), method="POST",
                    headers={"Authorization": "Bearer " + tok, "Content-Type": "image/jpeg"}), timeout=60)
                print("THUMBNAIL OK")
            except urllib.error.HTTPError as x:
                print("THUMBNAIL FAIL", x.code, re.findall(r'"reason": "(\w+)"', x.read().decode(errors="replace")))
        reel = ""
        if (d / "instagram.txt").exists():
            mark = d / "hold-instagram.txt"
            mark.write_text("Reel upload started. Check Instagram before removing this file.\n")
            r = subprocess.run([sys.executable, "scripts/upload_reel.py", "/tmp/video.mp4", "--caption-file", str(d / "instagram.txt"),
                                "--cover-ms", str(m.get("cover_ms", 1800)), "--publish"], capture_output=True, text=True)
            print(r.stdout, r.stderr[-500:])
            got = re.search(r"PUBLISHED (\S+)", r.stdout)
            if got or re.search(r"(CONTAINER|UPLOAD|STATUS) FAIL", r.stderr): mark.unlink()
            if not got: raise RuntimeError(f"유튜브는 완료({url}), 릴스 실패: " + r.stderr.strip()[-200:])
            reel = "\n" + got[1]
            (d / "uploaded.json").write_text(json.dumps({"id": vid[1], "url": url, "privacy": m.get("privacy", "private"), "instagram": got[1]}))
        subprocess.run(["git", "push", "origin", "--delete", branch], capture_output=True)
        # The YouTube API cannot turn ads on, so long-form notices link straight to the owner's setting
        ads = "" if reel else f"\n\n💰 수익 창출 켜기 (PC): https://studio.youtube.com/video/{vid[1]}/monetization/ads"
        print(send(f"✅ [알알] 유튜브{'·릴스' if reel else ''} 업로드 완료\n{m['title']}\n{url}{reel}{ads}") or "Telegram message sent")
    except Exception as x:
        failed = True
        print("FAILED", d.name, x)
        send(f"⚠️ [알알] 유튜브 업로드 실패\n{d.name}\n{str(x)[:200]}")
sys.exit(1 if failed else 0)
