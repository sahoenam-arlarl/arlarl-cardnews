"""Build the copy page for the newest blog posts: python3 scripts/build_blog.py out.html"""
import base64, io, json, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW = "https://raw.githubusercontent.com/sahoenam-arlarl/arlarl-cardnews/main/"
posts = []
for f in sorted(ROOT.glob("blog/*/post.json"), reverse=True)[:10]:
    post = json.loads(f.read_text(encoding="utf-8"))
    for b in post["blocks"]:
        if "img" in b:
            buf = io.BytesIO()
            im = Image.open(ROOT / b["img"]).convert("RGB")
            im.thumbnail((640, 800))
            im.save(buf, "JPEG", quality=80)
            b["data"] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            b["url"] = RAW + b["img"]
    posts.append(post)
data = json.dumps(posts, ensure_ascii=False).replace("<", "\\u003c")
html = (ROOT / "blog/template.html").read_text(encoding="utf-8")
Path(sys.argv[1]).write_text(html.replace("/*DATA*/[]", data), encoding="utf-8")
