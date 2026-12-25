"""Tell the owner on Telegram how publishing went. Never prints the token or chat id.

python3 scripts/notify.py        publish result; always exits 0 so it cannot affect publishing.
python3 scripts/notify.py test   connection test message; exits 1 if it was not delivered.
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

def send(text):
    """Return None when delivered, otherwise the reason."""
    missing = [n for n, v in (("TELEGRAM_BOT_TOKEN", TOKEN), ("TELEGRAM_CHAT_ID", CHAT)) if not v]
    if missing:
        return "secret is empty: " + ", ".join(missing)
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": text}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data, timeout=20):
            return None
    except urllib.error.HTTPError as e:
        hint = {400: "wrong chat id, or the bot chat was never started", 401: "wrong bot token",
                403: "bot blocked, or the chat was never started", 404: "wrong bot token"}.get(e.code, "")
        return f"Telegram answered {e.code} {hint}"
    except Exception as e:  # the URL holds the token, so never print the error itself
        return f"could not reach Telegram ({type(e).__name__})"

def results():
    """One message per new post, plus one if the run failed. Nothing new: no message."""
    for name in os.environ.get("POSTED", "").split():
        done = Path(name)
        link = json.loads(done.read_text()).get("permalink") or "https://www.instagram.com/arlarl_kor/"
        spec = done.parent / "cards.json"
        title = json.loads(spec.read_text()).get("meta", {}).get("title", "") if spec.exists() else ""
        yield "\n".join(filter(None, ["✅ [알알] 인스타그램 발행 완료", title, link]))
    if os.environ.get("PUBLISH_OUTCOME") == "failure":
        yield f"⚠️ [알알] 인스타그램 발행 중 오류\n원인 확인: {os.environ.get('RUN_URL', '')}"

if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        problem = send("🔔 [알알] 인스타그램 발행 알림이 연결되었습니다.")
        sys.exit(problem and f"FAIL {problem}")
    try:
        for text in results():
            print(send(text) or "Telegram message sent")
    except Exception as e:
        print(f"notification skipped ({type(e).__name__})")
