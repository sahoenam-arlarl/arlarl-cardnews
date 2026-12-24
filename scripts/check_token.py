"""Read-only check of the Instagram token. Publishes nothing and never prints the token."""
import json, os, sys, urllib.error, urllib.request

IG_USER_ID = "17841463083792290"
token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
if not token:
    sys.exit("IG_ACCESS_TOKEN secret is empty")

ok = False
for host in ("graph.facebook.com", "graph.instagram.com"):
    for path in (f"{IG_USER_ID}?fields=username", f"{IG_USER_ID}/content_publishing_limit"):
        req = urllib.request.Request(
            f"https://{host}/v26.0/{path}", headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                print("OK  ", host, path, json.load(res))
                ok = ok or path.endswith("content_publishing_limit")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace").replace(token, "***")
            print("FAIL", host, path, e.code, body[:300])
req = urllib.request.Request(
    f"https://graph.facebook.com/v26.0/debug_token?input_token={token}",
    headers={"Authorization": f"Bearer {token}"})
try:
    with urllib.request.urlopen(req, timeout=30) as res:
        d = json.load(res)["data"]
        print("INFO", {k: d.get(k) for k in ("type", "is_valid", "expires_at", "data_access_expires_at", "scopes")})
except urllib.error.HTTPError as e:
    print("INFO debug_token failed", e.code, e.read().decode(errors="replace").replace(token, "***")[:300])
# Diagnosis: is the token itself alive, and which permissions/pages does it still have? (public log: no names)
for label, path in (("me", "me?fields=id"), ("permissions", "me/permissions"),
                    ("pages", "me/accounts?fields=instagram_business_account")):
    req = urllib.request.Request(
        f"https://graph.facebook.com/v26.0/{path}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            d = json.load(res)
            if label == "me":
                print("DIAG token alive")
            elif label == "permissions":
                print("DIAG permissions", [p["permission"] for p in d["data"] if p["status"] == "granted"])
            else:
                print("DIAG pages", len(d["data"]), "linked_ig_matches",
                      any(p.get("instagram_business_account", {}).get("id") == IG_USER_ID for p in d["data"]))
    except urllib.error.HTTPError as e:
        print("DIAG", label, "FAIL", e.code, e.read().decode(errors="replace").replace(token, "***")[:300])
sys.exit(0 if ok else 1)
