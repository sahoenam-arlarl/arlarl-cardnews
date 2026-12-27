"""python3 scripts/reel.py FOLDER [out.mp4]   reel.json -> vertical video (1080x1920, 30fps, with sound)
python3 scripts/reel.py FOLDER check.jpg       one still per scene on a single sheet

All sound is synthesised here, so no music licence is needed.
"""
import json, math, re, subprocess, sys, tempfile, wave
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

cv2.setNumThreads(1)
ROOT = Path(__file__).resolve().parent.parent
W, H, FPS, BF, RATE = 1080, 1920, 30, 18, 44100   # BF = frames per beat (100 bpm)
L, R = 84, 940                                    # right side stays clear of the app's buttons
WARN = "경고: 지나친 음주는 뇌졸중, 기억력 손상이나 치매를 유발합니다. 음주운전은 자신과 다른 사람을 위태롭게 할 수 있습니다. 임신 중 음주는 기형아의 출생 위험을 높입니다."
# background top/bottom, text, accent, small text, liquid top/bottom. Same hues as render.py (owner's colors)
def th(a, b, fg, ac, sub, l1, l2): return dict(a=a, b=b, fg=fg, ac=ac, sub=sub, l1=l1, l2=l2)
AMBER = (186, 104, 22), (92, 42, 8)
BLACK = th((34, 27, 22), (14, 11, 9), (250, 243, 232), (240, 180, 84), (196, 182, 164), *AMBER)
THEMES = {
    "마트행사": th((92, 56, 34), (52, 29, 17), (252, 243, 230), (250, 196, 104), (222, 200, 178), *AMBER),
    "페어링": th((28, 48, 94), (11, 21, 48), (243, 246, 252), (242, 200, 118), (186, 199, 226), *AMBER),
    "바": th((96, 26, 44), (50, 11, 22), (252, 241, 238), (244, 190, 138), (228, 188, 186), *AMBER),
    "순위": th((243, 233, 214), (228, 212, 184), (46, 30, 20), (150, 70, 14), (104, 80, 58), (238, 180, 92), (214, 140, 52)),
}
THEMES["데이터"] = THEMES["순위"]


@lru_cache(None)
def font(size, weight):
    f = ImageFont.truetype(str(ROOT / "assets/PretendardVariable.woff2"), size)
    f.set_variation_by_axes([weight])
    return f

def ease(t): return 1 - (1 - min(max(t, 0), 1)) ** 4

def back(t):  # overshoots, then settles
    t = min(max(t, 0), 1) - 1
    return 1 + 2.4 * t ** 3 + 1.4 * t ** 2

def text(s, size, weight, color, width=R - L, smallest=30, track=-0.03):
    while font(size, weight).getlength(s) * (1 + track) > width:
        size -= 2
        if size < smallest:
            sys.exit(f"text too long for one line: {s}")
    f, x = font(size, weight), 0
    im = Image.new("RGBA", (int(f.getlength(s)) + size, int(size * 1.3)), (*color, 0))
    d = ImageDraw.Draw(im)
    for i, ch in enumerate(s):
        d.text((x, 0), ch, font=f, fill=(*color, 255))
        x += f.getlength(s[i:i + 2]) - f.getlength(s[i + 1:i + 2]) + size * track
    return np.asarray(im.crop((0, 0, max(1, int(x + size * .08)), im.height)))

def wrap(s, size, weight, width):
    out, line = [], ""
    for word in s.split(" "):
        if line and font(size, weight).getlength(f"{line} {word}") > width:
            out.append(line); line = word
        else:
            line = f"{line} {word}".strip()
    return out + [line]

def put(fr, layer, x, y, alpha=1.0):
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + layer.shape[1], W), min(y + layer.shape[0], H)
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    part = layer[y0 - y:y1 - y, x0 - x:x1 - x]
    a = part[..., 3:].astype(np.float32) * (alpha / 255)
    roi = fr[y0:y1, x0:x1]
    roi[:] = (roi + (part[..., :3].astype(np.float32) - roi) * a + .5).astype(np.uint8)

def rise(fr, layer, x, y, p, center=False):
    """Text slides up out of its own baseline."""
    if p <= 0: return
    p = ease(p); cut = int(layer.shape[0] * (1 - p))
    part = layer[:layer.shape[0] - cut]
    if len(part): put(fr, part, (W - layer.shape[1]) / 2 if center else x, y + cut)

def photo_card(path, mw, mh, focus=None):
    """Photo print with rounded corners. The whole photo is shown unless focus gives a crop box in percent."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    if focus:
        x0, y0, x1, y1 = (v / 100 for v in focus)
        im = im.crop((int(im.width * x0), int(im.height * y0), int(im.width * x1), int(im.height * y1)))
    if im.getchannel("A").getextrema()[0] < 250:   # cut-out bottle: give it paper to stand on
        paper = Image.new("RGBA", (int(im.width * 1.24), int(im.height * 1.1)), (252, 248, 240, 255))
        paper.alpha_composite(im, ((paper.width - im.width) // 2, (paper.height - im.height) // 2)); im = paper
    k = min(mw / im.width, mh / im.height)
    im = im.convert("RGB").resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    b = 14
    card = Image.new("RGB", (im.width + 2 * b, im.height + 2 * b), (255, 253, 248)); card.paste(im, (b, b))
    m = Image.new("L", (card.width * 2, card.height * 2)); ImageDraw.Draw(m).rounded_rectangle((0, 0, m.width - 1, m.height - 1), 52, fill=255)
    card.putalpha(m.resize(card.size, Image.LANCZOS))
    return np.asarray(card)

def stick(fr, card, cx, cy, angle, scale, sweep=None):
    """Draw a card rotated around its centre with a soft shadow and an optional glint."""
    h, w = card.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    c, s = abs(M[0, 0]), abs(M[0, 1]); nw, nh = int(h * s + w * c) + 90, int(h * c + w * s) + 90
    M[0, 2] += nw / 2 - w / 2; M[1, 2] += nh / 2 - h / 2
    if sweep is not None and -.3 < sweep < 1.3:
        xs = np.arange(w, dtype=np.float32) / w; ys = np.arange(h, dtype=np.float32)[:, None] / h
        g = (np.clip(1 - np.abs(xs + ys * .35 - sweep * 1.35) / .09, 0, 1) * 120).astype(np.uint8)
        card = card.copy(); card[..., :3] = cv2.add(card[..., :3], cv2.merge([g, g, g]))
    out = cv2.warpAffine(card, M, (nw, nh), flags=cv2.INTER_AREA if scale < .7 else cv2.INTER_LINEAR)
    small = cv2.GaussianBlur(cv2.resize(out[..., 3], (nw // 4, nh // 4), interpolation=cv2.INTER_AREA), (0, 0), 6)
    sh = np.zeros((nh, nw, 4), np.uint8); sh[..., 3] = cv2.resize(small, (nw, nh)) // 5 * 2
    put(fr, sh, cx - nw / 2 + 6, cy - nh / 2 + 24); put(fr, out, cx - nw / 2, cy - nh / 2)

def grad(a, b):
    t = np.linspace(0, 1, H)[:, None, None]
    g = (np.array(a) * (1 - t) + np.array(b) * t) + np.random.default_rng(1).uniform(-1.4, 1.4, (H, W, 1))
    return np.clip(g, 0, 255).astype(np.uint8)

def liquid(fr, level, k, th_, wet, amp=1.0):
    """Whisky up to `level` (y of the surface), with two slow waves, a bright rim and bubbles."""
    if level > H + 60: return
    x = np.arange(W, dtype=np.float32)
    y = level + amp * (20 * np.sin(x / 190 + k * .11) + 11 * np.sin(x / 83 - k * .17))
    top = max(int(y.min()) - 2, 0)
    if top < H:
        mask = (np.arange(top, H, dtype=np.float32)[:, None] - y[None] + .5).clip(0, 1)
        m = (mask * 255).astype(np.uint8)
        roi = fr[top:]; cv2.copyTo(wet[top:], m, roi)
    rim = tuple(int(c + (w - c) * .5) for c, w in zip(th_["l1"], (255, 238, 208)))
    cv2.polylines(fr, [np.stack([x, y], 1)[::12].astype(np.int32)], False, rim, 7, cv2.LINE_AA)
    for i in range(16):
        s = (i * 137.5) % 1000 / 1000; span = H + 40 - level
        if span < 80: break
        by = H + 20 - ((k * (2.2 + 2.6 * s) + i * 211) % span)
        bx = 40 + (i * 613) % (W - 80) + 9 * math.sin(k * .09 + i)
        if by > level + 46: cv2.circle(fr, (int(bx), int(by)), int(4 + 9 * s), rim, 2, cv2.LINE_AA)


class Scene:
    def __init__(self, spec, s, i, n):
        self.t, self.s, self.i, self.n, self.last = THEMES.get(spec["category"], BLACK), s, i, s["beats"] * BF, i == n - 1
        self.kind, t = s["type"], self.t
        self.head = text("알알 - 알콜을 알려드림", 38, 800, t["fg"])
        self.tag = text(spec["label"], 38, 700, t["ac"])
        T = lambda key, size, wt, col, **kw: [text(x, size, wt, col, **kw) for x in s.get(key, "").split("\n") if x]
        self.title = T("title", {"hook": 138, "item": 92}.get(self.kind, 112), 850, t["fg"], smallest=56)
        self.line = T("line", 46, 600, t["fg"], smallest=34)
        self.note = T("note", 32, 500, t["sub"], smallest=26)
        self.credit = [text(x, 24, 500, t["sub"]) for x in wrap(s["credit"], 24, 500, R - L)] if s.get("credit") else []
        mw, mh = {"hook": (330, 470) if len(s["paths"]) > 1 else (800, 560), "item": (640, 640), "photo": (860, 640), "end": (165, 260)}.get(self.kind, (300, 400))
        self.cards = [photo_card(p, mw, mh, s.get("focus")) for p in s["paths"]]
        self.big = text(s["big"], 210 if self.kind == "item" else 250, 900, t["ac"], smallest=90, track=-.05) if s.get("big") else None
        self.warn = [text(x, 29, 500, t["fg"]) for x in wrap(WARN, 29, 500, R - L)] if self.kind == "end" else []
        if self.kind == "bars":
            self.rows = [(text(a, 44, 700, t["fg"], 330), text(b, 60, 850, t["ac"], 250), v) for a, b, v in s["bars"]]

    def draw(self, k, gk, total):
        t = self.t
        fr = BASE[0].copy()
        lv = 1735 - 100 * gk / total                     # fills up as the video goes on
        liquid(fr, lv, gk, t, BASE[1])
        a = k if self.i == 0 else k - 5
        put(fr, self.head, L, 232); put(fr, self.tag, L, 284)
        getattr(self, self.kind)(fr, a if self.i else k + 9, k)   # first frame already shows the title
        cut = 8                                          # the whisky washes over the screen between scenes
        if not self.last and self.n - k <= cut:
            p = 1 - (self.n - k) / cut
            liquid(fr, lv + (-90 - lv) * p ** 1.6, gk, t, BASE[1], 2.2)
        if self.i and k < cut + 2:
            p = k / (cut + 2)
            liquid(fr, -90 + (lv + 90) * p ** 1.5, gk, t, BASE[1], 2.2)
        return fr

    def stack(self, fr, layers, y, k, start, lead=1.0):
        for j, im in enumerate(layers):
            rise(fr, im, L, y, (k - start - j * 3) / 12); y += int(im.shape[0] * lead)
        return y

    def hook(self, fr, k, raw):
        n = len(self.cards)
        for j, c in enumerate(self.cards):                # fan of cards
            p = back((k - j * 2 + 4) / 15); u = j - (n - 1) / 2
            sway = 1.2 * math.sin(raw * .07 + j)
            stick(fr, c, W / 2 + u * 138 * p, 1230 + abs(u) * 26 + (1 - p) * 500, -u * 7 * p + sway, 1, (raw - 34 - j * 5) / 14)
        y = self.stack(fr, self.title, 380, k, 0, .92)
        y = self.stack(fr, self.line, y + 18, k, 8, 1.05)
        self.stack(fr, self.note, 1530, k, 12, 1.08); self.stack(fr, self.credit, 1530 + 38 * len(self.note), k, 14)

    def item(self, fr, k, raw):
        if self.big is not None and k > 0:                # rank or price stamps in behind the photo
            g = 1 + .5 * (1 - ease(k / 9)); b = self.big
            if g > 1.004: b = cv2.resize(b, None, fx=g, fy=g)
            put(fr, b, L - 6, 322 + (self.big.shape[0] - b.shape[0]) / 2, min(k / 4, 1))
        p = back((k - 5) / 14)
        if k > 4:
            d = (raw / self.n - .5)
            c = self.cards[0]
            cy = 1235 - c.shape[0] / 2
            stick(fr, c, 575 + 14 * d, cy - (1 - p) * 760, 3 + 3 * d - 16 * (1 - p), 1 + .035 * raw / self.n, (k - 20) / 16)
            for j in range(18):                           # drops thrown up when the photo lands
                q = (k - 13) / FPS
                if 0 <= q < .9:
                    vx, vy = (j * 97 % 760) - 380, -500 - (j * 171 % 620)
                    x, yy = 575 + vx * (.5 + q), 1270 + vy * q + 1500 * q * q
                    cv2.circle(fr, (int(x), int(yy)), 4 + j % 8, self.t["l1"], -1, cv2.LINE_AA)
        y = self.stack(fr, self.title, 1300, k, 12, .95)
        y = self.stack(fr, self.line, y + 2, k, 16, 1.05)
        self.stack(fr, self.note + self.credit, 1540, k, 18, 1.02)

    def photo(self, fr, k, raw):
        c, p = self.cards[0], back((k - 2) / 14)
        stick(fr, c, 520, 400 + c.shape[0] / 2 - (1 - p) * 700, -1.6 + 2 * raw / self.n - 9 * (1 - p), 1 + .04 * raw / self.n, (k - 18) / 16)
        y = self.stack(fr, self.title, max(400 + c.shape[0] + 70, 960), k, 8, .95)
        self.stack(fr, self.line, y + 14, k, 14, 1.08)
        self.stack(fr, self.note + self.credit, 1540, k, 18, 1.02)

    def bars(self, fr, k, raw):
        y = self.stack(fr, self.title, 380, k, 0, .95) + 40
        top, step = max(abs(v) for *_, v in self.rows), min(150, (1510 - y) // len(self.rows))
        for j, (a, b, v) in enumerate(self.rows):
            p = ease((k - 6 - j * 4) / 20); yy = y + j * step
            if p <= 0: continue
            put(fr, a, L, yy, p); x1 = L + (R - L) * abs(v) / top * p
            put(fr, b, R - b.shape[1], yy - 12, p)
            cv2.line(fr, (L + 9, yy + 78), (int(max(x1, L + 10)) - 9, yy + 78), self.t["ac"], 18, cv2.LINE_AA)
        self.stack(fr, self.note, 1540, k, 18, 1.05)

    def words(self, fr, k, raw):
        y = 440
        if self.big is not None:
            rise(fr, self.big, L - 6, y, k / 12); y += self.big.shape[0] + 20
        y = self.stack(fr, self.title, y, k, 5, .98)
        self.stack(fr, self.line, y + 26, k, 12, 1.12); self.stack(fr, self.note, 1540, k, 18, 1.05)

    def end(self, fr, k, raw):
        y = self.stack(fr, self.title, 420, k, 0, .95)
        y = self.stack(fr, self.line, y + 16, k, 6, 1.08) + 50
        n = len(self.cards)
        for j, c in enumerate(self.cards):
            p = back((k - 8 - j * 3) / 13)
            if k > 8 + j * 3:
                stick(fr, c, W / 2 + (j - (n - 1) / 2) * 186, y + 140 + (1 - p) * 260, 2.5 * (-1) ** j, p, (raw - 50 - j * 5) / 14)
        self.stack(fr, self.warn, 1370, k, 10, 1.02)


def load(folder):
    spec, bad = json.loads((folder / "reel.json").read_text()), []
    kinds = {"hook", "item", "photo", "bars", "words", "end"}
    for i, s in enumerate(spec["scenes"], 1):
        if s.get("type") not in kinds: bad.append(f"scene {i}: type must be one of {sorted(kinds)}")
        s["paths"] = [folder / p if (folder / p).is_file() else ROOT / p for p in s.get("images", [])]
        bad += [f"scene {i}: missing file {p}" for p in s["paths"] if not p.is_file()]
        if s.get("type") in ("item", "photo") and len(s["paths"]) != 1: bad.append(f"scene {i}: needs exactly one image")
        if s["paths"] and s.get("type") in ("item", "photo") and not s.get("credit"): bad.append(f"scene {i}: photo needs a credit")
        if len(s["paths"]) > 5: bad.append(f"scene {i}: at most 5 images")
        if s.get("type") == "bars" and not s.get("note"): bad.append(f"scene {i}: bars need a source in note")
    if spec["scenes"][-1].get("type") != "end": bad.append("the last scene must be type end (it carries the warning)")
    sec = sum(s["beats"] for s in spec["scenes"]) * BF / FPS
    if not 10 <= sec <= 45: bad.append(f"length {sec:g}s, must be 10-45s")
    if WARN not in spec["caption"]: bad.append("caption needs the full warning sentence")
    if len(re.findall(r"#\S+", spec["caption"])) > 5: bad.append("at most 5 hashtags")
    if not spec.get("sources"): bad.append("sources is empty")
    if not 5 <= len(spec["youtube_title"]) <= 90: bad.append("youtube_title must be 5-90 characters")
    if bad: sys.exit("\n".join(bad))
    return spec


def music(scenes, starts, total):
    """Slow lounge groove: electric piano, upright bass, brushes. Glass clinks on photos, a pour on scene changes."""
    rng, sec, beat = np.random.default_rng(7), total / FPS, BF / FPS
    n = int(sec * RATE); out = np.zeros(n + RATE * 3)
    def add(at, snd, g):
        i = int(at * RATE)
        if 0 <= i < n: out[i:i + len(snd)] += snd * g
    tt = lambda d: np.arange(int(d * RATE)) / RATE
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    def keys(m, d):
        t = tt(d + .5); f = hz(m)
        return np.sin(2 * np.pi * f * t + 1.3 * np.exp(-t * 5) * np.sin(2 * np.pi * f * t)) * np.exp(-t * 2.2) * (1 + .16 * np.sin(2 * np.pi * 5 * t)) * np.minimum(t * 300, 1)
    def bass(m, d):
        t = tt(d); f = hz(m)
        return (np.sin(2 * np.pi * f * t) + .45 * np.sin(4 * np.pi * f * t) * np.exp(-t * 9)) * np.exp(-t * 3.4) * np.minimum(t * 400, 1) * np.minimum((d - t) * 60, 1)
    lp = lambda x, w: np.convolve(x, np.ones(w) / w, "same")
    t = tt(.3); kick = np.sin(2 * np.pi * (46 * t + 4 * (1 - np.exp(-t * 32)))) * np.exp(-t * 13)
    t = tt(.2); brush = lp(rng.normal(size=len(t)), 3) * np.exp(-t * 20) * np.minimum(t * 150, 1)
    t = tt(.07); hat = np.diff(rng.normal(size=len(t) + 1)) * np.exp(-t * 60)
    t = tt(1.6); clink = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in ((2093, 1, 4), (3310, .7, 6), (4870, .5, 9), (6620, .3, 14)))
    t = tt(.75); pour = (lp(rng.normal(size=len(t)), 14) * 2.2 + .12 * np.sin(2 * np.pi * (260 + 420 * t) * t + 3 * np.sin(2 * np.pi * 17 * t))) * np.sin(np.pi * t / .75) ** 1.5
    chords = [(38, (53, 57, 60, 64)), (43, (53, 57, 59, 64)), (36, (52, 55, 59, 62)), (45, (55, 58, 61, 64))]
    for b in range(int(sec / beat) + 1):
        at = b * beat; root, ch = chords[(b // 4) % 4]; q = b % 4; sw = beat * .64
        if q == 0:
            for m in ch: add(at, keys(m + 12, beat * 2), .075)
        if q == 2:
            for m in ch: add(at + sw, keys(m + 12, beat), .055)
        add(at, bass(root + (0, 7, 12, 10)[q], beat * .95), .42)
        if q in (0, 2): add(at, kick, .6)
        if q in (1, 3): add(at, brush, .5)
        add(at, hat, .05); add(at + sw, hat, .08)
    for s, st in zip(scenes, starts):
        if st: add(st / FPS - .32, pour, .5)
        if s.kind in ("item", "photo"): add((st + 17) / FPS, clink, .13)
    out = np.tanh(out[:n] * 1.1); f = int(.7 * RATE); out[-f:] *= np.linspace(1, 0, f) ** 1.5
    return (out / np.abs(out).max() * .88 * 32767).astype("<i2")


def frame(k):
    for s, st in zip(SCENES, STARTS):
        if k < st + s.n: return s.draw(k - st, k, TOTAL)

def encode(k): return frame(k).tobytes()

def main():
    global SCENES, STARTS, TOTAL, BASE
    folder = Path(sys.argv[1]).resolve(); out = Path(sys.argv[2]) if len(sys.argv) > 2 else folder / "reel.mp4"
    spec = load(folder); t = THEMES.get(spec["category"], BLACK)
    BASE = grad(t["a"], t["b"]), grad(t["l1"], t["l2"])
    SCENES = [Scene(spec, s, i, len(spec["scenes"])) for i, s in enumerate(spec["scenes"])]
    STARTS = [sum(s.n for s in SCENES[:i]) for i in range(len(SCENES))]; TOTAL = sum(s.n for s in SCENES)
    if out.suffix == ".jpg":
        ks = [int(a) for a in sys.argv[3:]] or [st + int(s.n * .7) for s, st in zip(SCENES, STARTS)]
        Image.fromarray(np.hstack([cv2.resize(frame(k), (486, 864), interpolation=cv2.INTER_AREA) for k in ks])).save(out, quality=88)
        return print(f"{len(SCENES)} scenes, {TOTAL / FPS:g}s: {out}")
    with tempfile.TemporaryDirectory() as tmp:
        snd = f"{tmp}/a.wav"
        with wave.open(snd, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE), w.writeframes(music(SCENES, STARTS, TOTAL).tobytes())
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", snd,
               "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "10M", "-bufsize", "20M",
               "-pix_fmt", "yuv420p", "-g", "60", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-af", "loudnorm=I=-15:TP=-1.5", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(out)]
        with get_context("fork").Pool() as pool, subprocess.Popen(cmd, stdin=subprocess.PIPE) as ff:
            for data in pool.imap(encode, range(TOTAL), chunksize=4): ff.stdin.write(data)
            ff.stdin.close()
            if ff.wait(): sys.exit("ffmpeg failed")
    print(f"{TOTAL / FPS:g}s, {out.stat().st_size / 1e6:.1f}MB: {out}")

if __name__ == "__main__":
    main()
