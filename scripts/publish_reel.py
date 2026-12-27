"""Render reels/<KST date>-am|pm/reel.json and post it as an Instagram Reel, then as a YouTube Short.

python3 scripts/publish_reel.py            publish today's waiting folders
python3 scripts/publish_reel.py check DIR  render and hand the video to Instagram without publishing anything

posted.json holds the links. hold-instagram.txt / hold-youtube.txt means the result is unknown: never retry
before looking at the account, because a retry could post twice.
"""
import json, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from notify import send

def run(*cmd):
    r = subprocess.run([sys.executable, *cmd], capture_output=True, text=True)
    print(r.stdout, r.stderr[-800:], flush=True)
    return r

def render(folder, video):
    r = run("scripts/reel.py", str(folder), video)
    if r.returncode: raise RuntimeError("영상 제작 실패: " + r.stderr.strip()[-200:])

def step(folder, name, cmd, ok, safe):
    """Run one upload. `ok` finds the link; `safe` matches errors that happen before anything can be public."""
    hold = folder / f"hold-{name}.txt"
    if hold.exists(): raise RuntimeError(f"{name}: 이전 결과가 확인되지 않아 건너뜀")
    hold.write_text("Upload started. Check the account before removing this file.\n")
    r = run(*cmd); m = re.search(ok, r.stdout)
    if m or re.search(safe, r.stderr): hold.unlink()
    if not m: raise RuntimeError(f"{name} 실패: " + r.stderr.strip()[-200:])
    return m[1]

def main():
    video = "/tmp/reel.mp4"
    if sys.argv[1:2] == ["check"]:
        render(Path(sys.argv[2]), video)
        sys.exit(run("scripts/upload_reel.py", video, "--cover-ms", "1800").returncode)
    today, failed = datetime.now(timezone(timedelta(hours=9))).date().isoformat(), False
    for src in sorted(Path("reels").glob(f"{today}-[ap]m/reel.json")):
        d, done = src.parent, src.parent / "posted.json"
        links = json.loads(done.read_text()) if done.exists() else {}
        if {"instagram", "youtube"} <= links.keys(): continue
        spec, errors = json.loads(src.read_text()), []
        try:
            if not (Path("posts") / spec["from"] / "posted.json").exists(): raise RuntimeError("from: 발행된 카드가 아님")
            for other in Path("reels").glob("*/posted.json"):
                if other != done and json.loads((other.parent / "reel.json").read_text()).get("from") == spec["from"]:
                    raise RuntimeError(f"이미 영상으로 올린 카드: {spec['from']}")
            render(d, video)
        except Exception as x:
            failed = True; print("FAILED", d.name, x); send(f"⚠️ [알알] 릴스·쇼츠 실패\n{d.name}\n{str(x)[:300]}"); continue
        cap = Path("/tmp/caption.txt"); cap.write_text(spec["caption"])
        jobs = {"instagram": (["scripts/upload_reel.py", video, "--caption-file", str(cap), "--cover-ms", "1800", "--publish"],
                              r"PUBLISHED (\S+)", r"(CONTAINER|UPLOAD|STATUS) FAIL"),
                "youtube": (["scripts/upload_youtube.py", video, "--title", spec["youtube_title"], "--description", spec["caption"], "--privacy", "public"],
                            r"UPLOADED id: (\S+)", r"(TOKEN|START) FAIL")}
        for name, (cmd, ok, safe) in jobs.items():
            if name in links: continue
            try:
                got = step(d, name, cmd, ok, safe)
                links[name] = got if name == "instagram" else f"https://youtube.com/shorts/{got}"
                done.write_text(json.dumps(links))
            except Exception as x:
                failed = True; errors.append(str(x)[:250]); print("FAILED", x)
        text = [("⚠️ [알알] 릴스·쇼츠 일부 실패" if errors else "✅ [알알] 릴스·쇼츠 발행 완료"), spec["youtube_title"], *links.values(), *errors]
        print(send("\n".join(text)) or "Telegram message sent")
    sys.exit(failed)

if __name__ == "__main__":
    main()
