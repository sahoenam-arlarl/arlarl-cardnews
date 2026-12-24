"""Usage: render.py cards.json OUTDIR  -> card1.jpg..cardN.jpg + caption.txt (1080x1350)."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H, M = 1080, 1350, 90
BG, FG, ACC, SUB = (20, 17, 15), (244, 237, 226), (214, 158, 74), (150, 138, 122)
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-{}.ttc"

def font(size, weight="Regular"):
    return ImageFont.truetype(FONT.format(weight), size, index=1)  # index 1 = Korean

def wrap(draw, text, f, width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = f"{line} {word}".strip()
            if line and draw.textlength(trial, font=f) > width:
                lines.append(line); line = word
            else:
                line = trial
        lines.append(line)
    return lines

def rows(img, d, data, base):
    """Item list: bottle photo on the left, name and price beside it."""
    d.text((M, 160), data["title"], font=font(60, "Bold"), fill=FG)
    d.rectangle((M, 250, M + 110, 258), fill=ACC)
    items = data["items"]
    top, bottom = 290, H - 140
    if len(items) > 3:
        sys.exit("max 3 items per card")
    rh = (bottom - top) // max(len(items), 2)
    for k, it in enumerate(items):
        y = top + k * rh
        box = (M, y + 10, M + 260, y + rh - 20)
        photo = ImageOps.exif_transpose(Image.open(base / it["image"])).convert("RGBA")
        photo = ImageOps.contain(photo, (box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
        img.paste(photo, (box[0] + (260 - photo.width) // 2, box[1] + (box[3] - box[1] - photo.height) // 2), photo)
        x, ty = M + 300, y + rh // 2 - 100
        for text, f, color in ((it["name"], font(38, "Bold"), FG), (it["price"], font(54, "Bold"), ACC), (it["note"], font(30), SUB)):
            for line in wrap(d, text, f, W - M - x):
                d.text((x, ty), line, font=f, fill=color); ty += f.size + 18
        if it.get("credit"):
            d.text((M, y + rh - 18), it["credit"], font=font(18), fill=SUB)

def card(data, n, total, out, base):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((M, 80), "알알 - 알콜을 알려드림  @Arlarl_kor", font=font(32, "Bold"), fill=ACC)
    d.text((W - M, 80), f"{n}/{total}", font=font(32), fill=SUB, anchor="ra")
    if data.get("items"):
        rows(img, d, data, base)
        return finish(img, d, out)
    title_f, body_f = font(76 if n == 1 else 60, "Bold"), font(42)
    title = wrap(d, data["title"], title_f, W - 2 * M)
    body = wrap(d, data["body"], body_f, W - 2 * M)
    th, bh = title_f.size + 26, body_f.size + 28
    height = len(title) * th + 90 + len(body) * bh
    top, bottom = 150, H - 140
    if data.get("image"):  # photo on top, text underneath; path is relative to cards.json
        ph = min(720, bottom - top - height - 60)
        if ph < 360:
            sys.exit(f"card {n}: text too long for a photo card")
        photo = ImageOps.exif_transpose(Image.open(base / data["image"])).convert("RGBA")
        # contain, not crop: bottles and logos must stay whole
        photo = ImageOps.contain(photo, (W - 2 * M, ph), Image.LANCZOS)
        img.paste(photo, ((W - photo.width) // 2, top + (ph - photo.height) // 2), photo)
        if data.get("credit"):
            d.text((W - M, top + ph + 8), data["credit"], font=font(24), fill=SUB, anchor="ra")
        y = top + ph + 60
    else:
        if height > bottom - top - 70:
            sys.exit(f"card {n}: text too long")
        y = (H - height) // 2
    for line in title:
        d.text((M, y), line, font=title_f, fill=FG); y += th
    d.rectangle((M, y + 24, M + 110, y + 32), fill=ACC); y += 90
    for line in body:
        d.text((M, y), line, font=body_f, fill=FG); y += bh
    finish(img, d, out)

def finish(img, d, out):
    warning = "경고: 지나친 음주는 뇌졸중, 기억력 손상이나 치매를 유발합니다. 음주운전은 자신과 다른 사람을 위태롭게 할 수 있습니다. 임신 중 음주는 기형아의 출생 위험을 높입니다."
    for k, line in enumerate(wrap(d, warning, font(22), W - 2 * M)):
        d.text((M, H - 112 + k * 32), line, font=font(22), fill=SUB)
    img.save(out, "JPEG", quality=92)

src = Path(sys.argv[1])
spec, outdir = json.loads(src.read_text()), Path(sys.argv[2])
outdir.mkdir(parents=True, exist_ok=True)
for i, c in enumerate(spec["cards"], 1):
    card(c, i, len(spec["cards"]), outdir / f"card{i}.jpg", src.parent)
(outdir / "caption.txt").write_text(spec["caption"])
