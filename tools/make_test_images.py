#!/usr/bin/env python3
"""
Generate simple illustrated TEST images (images/<slug>.jpg) for every product in data.js,
and write images/credits.js, so the app can be tested with pictures in place.

These are original, copyright-free illustrations drawn by this script (not photos) and
carry a small "test image" tag. Replace any of them with your own real photo by saving
the photo as images/<same file name>.jpg and updating its entry in images/credits.js
(author / license / source). Requires: pip install pillow

    py tools/make_test_images.py            # create missing ones
    py tools/make_test_images.py --force    # redraw all
"""
import json, math, os, re, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, S = 800, 500, 2          # output size and supersampling
TR = {"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u"}


def slug(n):
    s = re.sub("[çğıöşüâîû]", lambda m: TR[m.group(0)], n.lower())
    return re.sub("[^a-z0-9]+", "-", s).strip("-")[:40].rstrip("-")


def hexc(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


# English name -> (shape, main colour, optional second colour)
SPEC = {
 "Apple": ("round", "#c0392b"), "Pear": ("pear", "#b7c93c"), "Quince": ("pear", "#e2c232"),
 "Sweet cherry": ("cherries", "#8e1b2b"), "Sour cherry": ("cherries", "#c0202f"), "Strawberry": ("berry", "#d93a45"),
 "Apricot": ("round", "#f0a24a"), "Peach": ("round", "#f4a582"), "Nectarine": ("round", "#e8643f"),
 "Plum": ("oval", "#5b3a82"), "Mulberry": ("cluster", "#4a2a52"), "Loquat": ("oval", "#f0b840"),
 "Grape": ("cluster", "#6a4c93"), "Fig": ("pear", "#6b3f5e"), "Watermelon": ("slice", "#e0434e", "#3f8f3f"),
 "Melon": ("oval", "#e8d28a"), "Pomegranate": ("round", "#b0242f"), "Chestnut": ("round", "#7a4a2a"),
 "Persimmon": ("round", "#f08a24"), "Kiwi": ("slice", "#8bc34a", "#7a5a38"), "Orange": ("round", "#f39c12"),
 "Mandarin": ("round", "#f5922f"), "Lemon": ("lemon", "#f4d03f"), "Grapefruit": ("round", "#f2a65a"),
 "Banana": ("banana", "#f2d12e"), "Avocado": ("pear", "#5a7d2a"),
 "Tomato": ("round", "#d63a2a"), "Cucumber": ("long", "#3d8b3d"), "Pepper": ("pepper", "#4caf50"),
 "Eggplant": ("longpear", "#4b2a63"), "Zucchini": ("long", "#6aa84f"), "Green beans": ("pods", "#5fa043"),
 "Okra": ("pods", "#6b9b3a"), "Fresh borlotti beans": ("pods", "#c47a8a"), "Peas": ("pods", "#7ab648"),
 "Fresh broad beans": ("pods", "#8bc34a"), "Artichoke": ("artichoke", "#7a9a5a"), "Asparagus": ("spears", "#7cb342"),
 "Corn": ("corn", "#f2c230"), "Carrot": ("cone", "#f08a24"), "Potato": ("oval", "#c19a6b"),
 "Onion": ("bulb", "#c98a4b"), "Spring onion": ("spears", "#a5d06a"), "Garlic": ("bulb", "#efe6d8"),
 "Leek": ("spears", "#9fcf7a"), "Celeriac": ("round", "#d8caa0"), "Spinach": ("leaves", "#2f7d32"),
 "White cabbage": ("cabbage", "#b5d99c"), "Red cabbage": ("cabbage", "#8e4a8f"), "Black kale (cavolo nero)": ("leaves", "#1f4d2b"),
 "Cauliflower": ("florets", "#f1ead2"), "Broccoli": ("florets", "#3f8f3f"), "Brussels sprouts": ("sprouts", "#6aa84f"),
 "Swiss chard": ("leaves", "#3f8f4f"), "Radish": ("round", "#d6334a"), "Beetroot": ("round", "#8a1f4a"),
 "Turnip": ("round", "#e9e1ef"), "Pumpkin": ("pumpkin", "#f08a24"), "Purslane": ("leaves", "#6aa84f"),
 "Lettuce": ("leaves", "#7cc060"), "Arugula": ("leaves", "#4f9a3a"), "Garden cress": ("leaves", "#5aa84a"),
 "Aegean wild greens (chicory, mallow, golden thistle)": ("leaves", "#4f8a3a"),
 "Parsley": ("leaves", "#3f8f3f"), "Dill": ("leaves", "#6fae5a"), "Mint": ("leaves", "#2f9a5a"), "Fennel": ("bulb", "#d9e6b8"),
}
KIND_BG = {"m": ("#fbf1e4", "#f1dcc0"), "s": ("#f1f6e8", "#dfeccb"), "l": ("#eef6ea", "#d6e8cc"), "o": ("#eef6ea", "#d3e6c8")}
LEAF = (63, 140, 70)


class Canvas:
    def __init__(self, kind):
        self.im = Image.new("RGB", (W * S, H * S))
        a, b = (hexc(x) for x in KIND_BG.get(kind, KIND_BG["m"]))
        px = ImageDraw.Draw(self.im)
        for y in range(H * S):
            t = y / (H * S)
            px.line([(0, y), (W * S, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
        self.d = ImageDraw.Draw(self.im, "RGBA")
        self.cx, self.cy = W * S // 2, int(H * S * 0.52)

    def shadow(self, rx, ry, dy):
        sh = Image.new("RGBA", self.im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(sh)
        d.ellipse([self.cx - rx, self.cy + dy - ry, self.cx + rx, self.cy + dy + ry], fill=(0, 0, 0, 70))
        sh = sh.filter(ImageFilter.GaussianBlur(14 * S))
        self.im.paste(sh, (0, 0), sh); self.d = ImageDraw.Draw(self.im, "RGBA")

    def ell(self, cx, cy, rx, ry, c, shine=True):
        d = self.d; d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=c + (255,))
        d.ellipse([cx - rx * .96, cy - ry * .96 + ry * .12, cx + rx * .96, cy + ry * .96], fill=shade(c, .9) + (90,))
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=shade(c, .72) + (255,), width=3 * S)
        if shine:
            d.ellipse([cx - rx * .55, cy - ry * .62, cx - rx * .1, cy - ry * .28], fill=(255, 255, 255, 85))

    def leaf(self, x, y, ang, ln, wd, c=LEAF):
        pts = []
        for i in range(21):
            t = i / 20; r = math.sin(math.pi * t) * wd
            pts.append((t * ln, r))
        for i in range(20, -1, -1):
            t = i / 20; pts.append((t * ln, -math.sin(math.pi * t) * wd))
        ca, sa = math.cos(ang), math.sin(ang)
        self.d.polygon([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts], fill=c + (255,), outline=shade(c, .7) + (255,))

    def stem(self, x, y, h=40 * S, w=7 * S):
        self.d.line([(x, y), (x + 6 * S, y - h)], fill=(96, 70, 40, 255), width=w)


def draw(cv, shape, main, second):
    c = hexc(main); cx, cy, d = cv.cx, cv.cy, cv.d; u = S
    R = 120 * u
    if shape == "round":
        cv.shadow(R, 26 * u, R - 6 * u); cv.ell(cx, cy, R, R * .96, c); cv.stem(cx, cy - R * .92); cv.leaf(cx + 6 * u, cy - R * .95, -.5, 80 * u, 20 * u)
    elif shape == "oval":
        cv.shadow(150 * u, 24 * u, 100 * u); cv.ell(cx, cy, 150 * u, 105 * u, c); cv.stem(cx + 60 * u, cy - 98 * u, 24 * u)
    elif shape == "lemon":
        cv.shadow(160 * u, 22 * u, 95 * u); cv.ell(cx, cy, 150 * u, 95 * u, c); cv.ell(cx + 150 * u, cy, 20 * u, 14 * u, shade(c, .9), False); cv.ell(cx - 150 * u, cy, 20 * u, 14 * u, shade(c, .9), False)
    elif shape in ("pear", "longpear"):
        h = 1.25 if shape == "longpear" else 1.0
        cv.shadow(R, 24 * u, 150 * u * h); cv.ell(cx, cy + 60 * u * h, 105 * u, 105 * u * h, c, False); cv.ell(cx, cy - 55 * u * h, 68 * u, 85 * u * h, c)
        cv.stem(cx, cy - 135 * u * h); cv.leaf(cx + 6 * u, cy - 140 * u * h, -.4, 70 * u, 18 * u)
    elif shape == "cherries":
        cv.shadow(150 * u, 20 * u, 120 * u)
        for dx in (-65 * u, 65 * u):
            d.line([(cx, cy - 190 * u), (cx + dx, cy + 10 * u)], fill=(96, 120, 50, 255), width=6 * u)
            cv.ell(cx + dx, cy + 60 * u, 62 * u, 62 * u, c)
        cv.leaf(cx, cy - 190 * u, .2, 90 * u, 22 * u)
    elif shape == "berry":
        cv.shadow(110 * u, 20 * u, 130 * u); cv.ell(cx, cy - 25 * u, 105 * u, 90 * u, c, False)
        d.polygon([(cx - 100 * u, cy + 15 * u), (cx + 100 * u, cy + 15 * u), (cx, cy + 135 * u)], fill=c + (255,))
        cv.ell(cx - 50 * u, cy - 55 * u, 32 * u, 18 * u, hexc("#f7a8ad"), False)
        for i in range(14):
            sx = cx - 70 * u + (i % 5) * 35 * u + (i // 5) * 12 * u; sy = cy - 35 * u + (i // 5) * 50 * u
            d.ellipse([sx - 4 * u, sy - 6 * u, sx + 4 * u, sy + 6 * u], fill=(250, 230, 130, 255))
        for a in range(-2, 3):
            cv.leaf(cx, cy - 105 * u, -math.pi / 2 + a * .55, 60 * u, 14 * u)
    elif shape == "cluster":
        cv.shadow(130 * u, 20 * u, 150 * u)
        for row in range(5):
            n = 5 - abs(row - 2) if row <= 2 else 5 - row + 0
            n = [3, 4, 5, 4, 3][row] if row < 5 else 1
            for k in range(n):
                x = cx + (k - (n - 1) / 2) * 62 * u; y = cy - 90 * u + row * 55 * u
                cv.ell(x, y, 34 * u, 34 * u, c)
        cv.stem(cx, cy - 115 * u, 50 * u); cv.leaf(cx + 10 * u, cy - 130 * u, -.3, 110 * u, 28 * u)
    elif shape == "slice":
        cv.shadow(170 * u, 20 * u, 60 * u); cv.ell(cx, cy, 170 * u, 170 * u, hexc(second), False)
        cv.ell(cx, cy, 150 * u, 150 * u, (240, 245, 225), False); cv.ell(cx, cy, 135 * u, 135 * u, c, False)
        for i in range(14):
            a = i / 14 * 2 * math.pi; d.ellipse([cx + 75 * u * math.cos(a) - 7 * u, cy + 75 * u * math.sin(a) - 10 * u, cx + 75 * u * math.cos(a) + 7 * u, cy + 75 * u * math.sin(a) + 10 * u], fill=(40, 30, 30, 255))
        if main == "#8bc34a":
            cv.ell(cx, cy, 30 * u, 30 * u, (245, 245, 215), False)
    elif shape == "banana":
        cv.shadow(180 * u, 20 * u, 100 * u)
        d.arc([cx - 200 * u, cy - 170 * u, cx + 200 * u, cy + 120 * u], 15, 165, fill=shade(c, .72) + (255,), width=84 * u)
        d.arc([cx - 200 * u, cy - 170 * u, cx + 200 * u, cy + 120 * u], 15, 165, fill=c + (255,), width=70 * u)
        d.ellipse([cx - 208 * u, cy - 60 * u, cx - 176 * u, cy - 30 * u], fill=(110, 80, 40, 255))
    elif shape == "long":
        cv.shadow(210 * u, 18 * u, 90 * u)
        d.rounded_rectangle([cx - 210 * u, cy - 70 * u, cx + 210 * u, cy + 70 * u], radius=70 * u, fill=c + (255,), outline=shade(c, .7) + (255,), width=3 * u)
        d.rounded_rectangle([cx - 190 * u, cy - 50 * u, cx + 180 * u, cy - 14 * u], radius=24 * u, fill=(255, 255, 255, 60))
        d.rectangle([cx + 205 * u, cy - 28 * u, cx + 232 * u, cy + 28 * u], fill=(96, 120, 50, 255))
    elif shape == "pepper":
        cv.shadow(110 * u, 20 * u, 150 * u)
        for dx in (-62 * u, 0, 62 * u):
            cv.ell(cx + dx, cy + 15 * u, 62 * u, 128 * u, c, dx == 0)
        cv.stem(cx, cy - 110 * u, 50 * u, 12 * u)
    elif shape == "pods":
        cv.shadow(170 * u, 18 * u, 100 * u)
        for k, off in enumerate((-70 * u, 0, 70 * u)):
            d.arc([cx - 220 * u, cy - 120 * u + off, cx + 220 * u, cy + 140 * u + off], 200, 340, fill=shade(c, .7) + (255,), width=52 * u)
            d.arc([cx - 220 * u, cy - 120 * u + off, cx + 220 * u, cy + 140 * u + off], 200, 340, fill=c + (255,), width=40 * u)
    elif shape == "artichoke":
        cv.shadow(110 * u, 20 * u, 150 * u); cv.ell(cx, cy + 20 * u, 110 * u, 125 * u, c, False)
        for row in range(4):
            for k in range(5 - row % 2):
                x = cx + (k - (4 - row % 2) / 2) * 44 * u; y = cy - 60 * u + row * 48 * u
                d.polygon([(x - 26 * u, y - 24 * u), (x + 26 * u, y - 24 * u), (x, y + 26 * u)], fill=shade(c, 1.0 + .08 * row) + (255,), outline=shade(c, .65) + (255,))
        cv.stem(cx, cy + 140 * u, 40 * u, 14 * u)
    elif shape == "spears":
        cv.shadow(160 * u, 16 * u, 120 * u)
        for k in range(7):
            x = cx + (k - 3) * 44 * u
            d.rounded_rectangle([x - 14 * u, cy - 140 * u, x + 14 * u, cy + 130 * u], radius=14 * u, fill=c + (255,), outline=shade(c, .7) + (255,), width=2 * u)
            d.rounded_rectangle([x - 7 * u, cy - 130 * u, x - 1 * u, cy + 100 * u], radius=4 * u, fill=(255, 255, 255, 70))
        d.rectangle([cx - 160 * u, cy + 40 * u, cx + 160 * u, cy + 56 * u], fill=(200, 160, 90, 255))
    elif shape == "corn":
        cv.shadow(180 * u, 18 * u, 100 * u)
        d.rounded_rectangle([cx - 170 * u, cy - 70 * u, cx + 170 * u, cy + 70 * u], radius=60 * u, fill=c + (255,), outline=shade(c, .7) + (255,), width=3 * u)
        for i in range(10):
            for j in range(3):
                d.ellipse([cx - 150 * u + i * 33 * u, cy - 48 * u + j * 40 * u, cx - 124 * u + i * 33 * u, cy - 22 * u + j * 40 * u], fill=shade(c, 1.12 - j * .05) + (255,))
        cv.leaf(cx - 170 * u, cy + 20 * u, math.pi * .98, 160 * u, 40 * u); cv.leaf(cx - 170 * u, cy - 5 * u, math.pi * 1.06, 150 * u, 34 * u)
    elif shape == "cone":
        cv.shadow(180 * u, 18 * u, 100 * u)
        d.polygon([(cx - 170 * u, cy - 60 * u), (cx - 170 * u, cy + 60 * u), (cx + 190 * u, cy)], fill=c + (255,), outline=shade(c, .7) + (255,))
        d.ellipse([cx - 200 * u, cy - 62 * u, cx - 140 * u, cy + 62 * u], fill=c + (255,), outline=shade(c, .7) + (255,), width=3 * u)
        for k in range(4):
            d.line([(cx - 120 * u + k * 60 * u, cy - 28 * u + k * 5 * u), (cx - 100 * u + k * 60 * u, cy - 14 * u + k * 4 * u)], fill=shade(c, .75) + (255,), width=3 * u)
        for a in (-.5, 0, .5):
            cv.leaf(cx - 180 * u, cy, math.pi + a * .5, 150 * u, 22 * u)
    elif shape == "bulb":
        cv.shadow(110 * u, 20 * u, 140 * u); cv.ell(cx, cy + 20 * u, 115 * u, 105 * u, c)
        d.polygon([(cx - 36 * u, cy - 60 * u), (cx + 36 * u, cy - 60 * u), (cx + 6 * u, cy - 150 * u)], fill=shade(c, 1.05) + (255,), outline=shade(c, .7) + (255,))
        for k in (-60, -20, 20, 60):
            d.arc([cx + k * u - 40 * u, cy - 60 * u, cx + k * u + 40 * u, cy + 130 * u], 100, 260, fill=shade(c, .72) + (255,), width=3 * u)
    elif shape == "cabbage":
        cv.shadow(130 * u, 20 * u, 130 * u); cv.ell(cx, cy, 130 * u, 125 * u, c)
        for k in range(5):
            d.arc([cx - 110 * u + k * 12 * u, cy - 110 * u, cx + 110 * u - k * 12 * u, cy + 110 * u], 200 + k * 8, 340 - k * 8, fill=shade(c, .65) + (255,), width=4 * u)
        d.line([(cx, cy - 115 * u), (cx, cy + 115 * u)], fill=shade(c, .7) + (255,), width=4 * u)
    elif shape == "florets":
        cv.shadow(130 * u, 20 * u, 140 * u)
        d.rounded_rectangle([cx - 38 * u, cy + 20 * u, cx + 38 * u, cy + 140 * u], radius=14 * u, fill=hexc("#9fcf7a") + (255,))
        for (dx, dy, r) in [(-90, -20, 62), (90, -20, 62), (0, -70, 70), (-45, 30, 58), (45, 30, 58), (0, 5, 60)]:
            cv.ell(cx + dx * u, cy + dy * u, r * u, r * .9 * u, c)
    elif shape == "sprouts":
        cv.shadow(160 * u, 20 * u, 100 * u)
        for (dx, dy) in [(-110, 20), (0, 40), (110, 20), (-55, -50), (55, -50)]:
            cv.ell(cx + dx * u, cy + dy * u, 62 * u, 62 * u, c)
            d.arc([cx + dx * u - 42 * u, cy + dy * u - 42 * u, cx + dx * u + 42 * u, cy + dy * u + 42 * u], 200, 340, fill=shade(c, .65) + (255,), width=3 * u)
    elif shape == "pumpkin":
        cv.shadow(160 * u, 22 * u, 110 * u)
        for dx in (-85, 85):
            cv.ell(cx + dx * u, cy + 10 * u, 80 * u, 105 * u, shade(c, .93), False)
        cv.ell(cx - 42 * u, cy + 10 * u, 80 * u, 112 * u, shade(c, .98), False); cv.ell(cx + 42 * u, cy + 10 * u, 80 * u, 112 * u, shade(c, .98), False); cv.ell(cx, cy + 10 * u, 76 * u, 118 * u, c)
        cv.stem(cx, cy - 100 * u, 50 * u, 16 * u)
    elif shape == "leaves":
        cv.shadow(180 * u, 16 * u, 90 * u)
        n = 9
        for k in range(n):
            ang = -math.pi + (k + .5) * math.pi / n * 1.0
            cv.leaf(cx, cy + 90 * u, ang - 0.0, 190 * u + (k % 3) * 22 * u, 38 * u, shade(c, .85 + .06 * (k % 4)))
        d.ellipse([cx - 14 * u, cy + 76 * u, cx + 14 * u, cy + 104 * u], fill=(110, 85, 50, 255))


def tag(cv, text="test image"):
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15 * S) if os.path.exists("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") else ImageFont.load_default()
    d = cv.d; tw = d.textlength(text, font=f)
    x0, y0 = 14 * S, H * S - 38 * S
    d.rounded_rectangle([x0, y0, x0 + tw + 20 * S, y0 + 26 * S], radius=13 * S, fill=(0, 0, 0, 110))
    d.text((x0 + 10 * S, y0 + 3 * S), text, fill=(255, 255, 255, 235), font=f)


def main():
    force = "--force" in sys.argv
    src = open(os.path.join(ROOT, "data.js"), encoding="utf-8").read()
    prods = re.findall(r'\{n:"([^"]+)",e:"([^"]+)",k:"(.)"', src)
    os.makedirs(os.path.join(ROOT, "images"), exist_ok=True)
    cred_path = os.path.join(ROOT, "images", "credits.js")
    credits = {}
    if os.path.exists(cred_path):
        m = re.search(r"MEVSIMI_IMAGES=(\{.*\});", open(cred_path, encoding="utf-8").read(), re.S)
        if m:
            try: credits = json.loads(m.group(1))
            except ValueError: pass
    made = 0
    for tr, en, kind in prods:
        sl = slug(tr); path = os.path.join(ROOT, "images", sl + ".jpg")
        spec = SPEC.get(en)
        if not spec:
            print("no drawing for", en); continue
        if sl in credits and "Test illustration" not in credits[sl].get("author", ""):
            print("= keeping your own photo:", tr); continue
        if os.path.exists(path) and sl in credits and not force:
            continue
        cv = Canvas(kind); draw(cv, spec[0], spec[1], spec[2] if len(spec) > 2 else None); tag(cv)
        cv.im.resize((W, H), Image.LANCZOS).save(path, "JPEG", quality=86)
        credits[sl] = {"file": f"images/{sl}.jpg", "author": "Test illustration (generated)", "license": "CC0", "source": ""}
        made += 1
    body = json.dumps(credits, ensure_ascii=False, indent=1, sort_keys=True)
    open(cred_path, "w", encoding="utf-8").write("/* Photo credits. Generated by tools/fetch_images.py / make_test_images.py - edit entries when you add your own photos. */\n" f"window.MEVSIMI_IMAGES={body};\n")
    print(f"Done: {made} images drawn, {len(credits)} entries in credits.js")


if __name__ == "__main__":
    main()
