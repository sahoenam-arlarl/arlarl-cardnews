"""Tell the owner on Telegram that a blog post is ready to paste. Reads blog/ready.json."""
import json, sys
from pathlib import Path
from notify import send

ready = json.loads(Path("blog/ready.json").read_text(encoding="utf-8"))
problem = send("\n".join(["📝 [알알] 블로그 글 발행 준비 완료", ready["title"], "", "복사하러 가기: " + ready["page"],
                          "네이버 글쓰기: https://blog.naver.com/GoBlogWrite.naver"]))
print(problem or "Telegram message sent")
sys.exit(1 if problem else 0)
