"""Map with a pin from OpenStreetMap tiles. Usage: mapimg.py LAT LON OUT.png [WIDTH HEIGHT]
render.py prints the required OpenStreetMap credit on the map."""
import io, math, sys, urllib.request
from PIL import Image, ImageDraw

def make(lat, lon, out, w=440, h=610, zoom=16):
    n = 2 ** zoom * 256
    x0 = int((lon + 180) / 360 * n - w / 2)
    y0 = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n - h / 2)
    img = Image.new("RGB", (w, h))
    for tx in range(x0 // 256, (x0 + w - 1) // 256 + 1):
        for ty in range(y0 // 256, (y0 + h - 1) // 256 + 1):
            req = urllib.request.Request(f"https://tile.openstreetmap.org/{zoom}/{tx}/{ty}.png", headers={"User-Agent": "arlarl-card-maker/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                img.paste(Image.open(io.BytesIO(r.read())).convert("RGB"), (tx * 256 - x0, ty * 256 - y0))
    d, cx, cy = ImageDraw.Draw(img), w // 2, h // 2
    d.polygon([(cx - 21, cy - 38), (cx + 21, cy - 38), (cx, cy)], fill="#DD1201")
    d.ellipse((cx - 27, cy - 76, cx + 27, cy - 22), fill="#DD1201", outline="white", width=4)
    d.ellipse((cx - 10, cy - 59, cx + 10, cy - 39), fill="white")
    img.save(out)

if __name__ == "__main__":
    a = sys.argv[1:]
    make(float(a[0]), float(a[1]), a[2], *map(int, a[3:5]))
