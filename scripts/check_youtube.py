"""Check of the YouTube upload credentials. Uploads no video and never prints a credential."""
import json, os, sys, urllib.error, urllib.parse, urllib.request

NAMES = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
vals = {n: os.environ.get(n, "").strip() for n in NAMES}
for n in NAMES:
    print("SECRET", n, "present" if vals[n] else "MISSING")
if not all(vals.values()):
    sys.exit(1)


def error_code(e):
    """Only Google's short error code, so nothing private reaches the public log."""
    try:
        d = json.loads(e.read().decode(errors="replace"))
    except ValueError:
        return "unreadable"
    err = d.get("error")
    if isinstance(err, dict):
        return [x.get("reason") for x in err.get("errors", [])] or err.get("status")
    return err


body = urllib.parse.urlencode({
    "client_id": vals["YT_CLIENT_ID"], "client_secret": vals["YT_CLIENT_SECRET"],
    "refresh_token": vals["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
try:
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", body, timeout=30) as res:
        tok = json.load(res)
except urllib.error.HTTPError as e:
    sys.exit(f"TOKEN FAIL {e.code} {error_code(e)}")
print("TOKEN OK scope:", tok.get("scope"))
left = tok.get("refresh_token_expires_in")
print("TOKEN expiry:", f"{left / 86400:.1f} days left (app was in Testing)" if left else "no time limit reported")

# Opens an upload session but sends no video data, so nothing appears on the channel.
meta = json.dumps({"snippet": {"title": "connection check"}, "status": {"privacyStatus": "private"}}).encode()
req = urllib.request.Request(
    "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
    data=meta, headers={"Authorization": "Bearer " + tok["access_token"],
                        "Content-Type": "application/json; charset=UTF-8",
                        "X-Upload-Content-Type": "video/mp4"})
try:
    with urllib.request.urlopen(req, timeout=30) as res:
        print("UPLOAD PERMISSION OK" if res.headers.get("Location") else "UPLOAD no session returned")
except urllib.error.HTTPError as e:
    sys.exit(f"UPLOAD FAIL {e.code} {error_code(e)}")
