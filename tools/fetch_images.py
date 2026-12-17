#!/usr/bin/env python3
"""
Fetch license-safe photos for the products in data.js from Wikimedia Commons.

Run it from the project folder, on a computer with normal internet access:

    py tools/fetch_images.py            (Windows)
    python3 tools/fetch_images.py       (macOS / Linux)

What it does
  * Reads the product names (Turkish + English) from data.js.
  * Searches Wikimedia Commons for a real photo of each product, preferring
    files whose title, description or categories mention Turkey / Türkiye.
  * Accepts ONLY Public Domain and CC0 files (no attribution needed by law,
    but the credit is still recorded and shown in the app).
    Add --allow-by to also accept CC BY / CC BY-SA (attribution is then required
    and the app shows it).
  * Saves a 800 px JPEG to images/<slug>.jpg and writes images/credits.js,
    which the app reads. Products without a safe photo keep their emoji placeholder.

Options
  --only "Elma,Armut"   only these Turkish names
  --force               re-download even if the file exists
  --allow-by            also accept CC BY and CC BY-SA
  --dry-run             search and report, download nothing
  --width 800           thumbnail width in pixels

Always review the result (open images/ and glance at each photo). Automatic
matching can pick a wrong or unflattering photo; delete it and re-run, or
replace it by hand (keep the file name and edit images/credits.js).
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request, urllib.error

API = "https://commons.wikimedia.org/w/api.php"
UA = "YedimMevsimYesil-ImageFetcher/1.0 (educational seasonal produce app; contact: project owner)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TRMAP = {"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u"}


def slug(n):
    s = n.lower()
    s = re.sub("[çğıöşüâîû]", lambda m: TRMAP[m.group(0)], s)
    s = re.sub("[^a-z0-9]+", "-", s).strip("-")[:40]
    return s.rstrip("-")


# English names -> better search terms (scientific or common names Commons uses)
ALIASES = {
    "Sweet cherry": "cherry", "Sour cherry": "sour cherry", "Quince": "quince fruit",
    "Loquat": "loquat fruit", "Persimmon": "persimmon fruit", "Mandarin": "mandarin orange",
    "Fresh borlotti beans": "borlotti beans", "Green beans": "green beans",
    "Fresh broad beans": "broad beans", "Black kale (cavolo nero)": "cavolo nero",
    "Aegean wild greens (chicory, mallow, golden thistle)": "wild greens chicory Aegean",
    "Onion": "onion bulb", "Spring onion": "spring onion", "Pepper": "green pepper vegetable",
    "Corn": "sweet corn cob", "Pumpkin": "pumpkin vegetable", "Arugula": "arugula rocket",
    "Garden cress": "garden cress", "Mulberry": "mulberry fruit", "Fig": "fig fruit",
    "Chestnut": "chestnut edible", "Radish": "radish vegetable", "Beetroot": "beetroot",
    "Swiss chard": "chard", "Purslane": "purslane",
}
BAD_WORDS = ("illustration", "drawing", "painting", "botanical", "diagram", "map", "logo",
             "flag", "icon", "stamp", "poster", "engraving", "sketch", "tree.", "flower")
OK_LICENSE = ("cc0", "public domain", "pdm", "pd-")
BY_LICENSE = ("cc by", "cc-by")


def http_json(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def http_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def search(query, width):
    data = http_json({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": query + " filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 20, "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime|size", "iiurlwidth": width,
    })
    return list((data.get("query") or {}).get("pages", {}).values())


def license_kind(meta, allow_by):
    lic = (meta.get("LicenseShortName", {}).get("value") or "").lower()
    usage = (meta.get("UsageTerms", {}).get("value") or "").lower()
    text = lic + " " + usage
    if any(k in text for k in OK_LICENSE) and "cc by" not in text:
        return "free"
    if allow_by and any(k in text for k in BY_LICENSE) and "nc" not in text.split() and "-nc" not in text and " nc" not in text:
        return "by"
    return None


def score(page, names, allow_by):
    ii = (page.get("imageinfo") or [None])[0]
    if not ii or ii.get("mime") != "image/jpeg":
        return None
    meta = ii.get("extmetadata") or {}
    kind = license_kind(meta, allow_by)
    if not kind:
        return None
    title = page.get("title", "").lower()
    if any(w in title for w in BAD_WORDS):
        return None
    if ii.get("width", 0) < 600 or ii.get("height", 0) < 400:
        return None
    desc = strip_html(meta.get("ImageDescription", {}).get("value")).lower()
    cats = (meta.get("Categories", {}).get("value") or "").lower()
    blob = " ".join([title, desc, cats])
    sc = 0
    if re.search(r"turk|türk|anatolia|izmir|istanbul|antalya|ankara|mersin|bursa|aegean|marmara", blob):
        sc += 4
    if any(n.lower() in title for n in names):
        sc += 3
    if any(n.lower() in blob for n in names):
        sc += 1
    if kind == "free":
        sc += 2  # prefer no-attribution licenses
    sc += min(ii.get("width", 0), 4000) / 4000.0
    return sc, kind, ii, meta


def read_products():
    src = open(os.path.join(ROOT, "data.js"), encoding="utf-8").read()
    items = []
    for m in re.finditer(r'\{n:"([^"]+)",e:"([^"]+)"', src):
        items.append((m.group(1), m.group(2)))
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--allow-by", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--width", type=int, default=800)
    a = ap.parse_args()

    img_dir = os.path.join(ROOT, "images"); os.makedirs(img_dir, exist_ok=True)
    cred_path = os.path.join(img_dir, "credits.js")
    credits = {}
    if os.path.exists(cred_path):
        m = re.search(r"MEVSIMI_IMAGES=(\{.*\});", open(cred_path, encoding="utf-8").read(), re.S)
        if m:
            try: credits = json.loads(m.group(1))
            except ValueError: credits = {}

    only = {x.strip().lower() for x in a.only.split(",")} if a.only else None
    products = read_products()
    if not products:
        sys.exit("No products found in data.js")
    missing = []
    for tr, en in products:
        if only and tr.lower() not in only:
            continue
        sl = slug(tr); file = f"images/{sl}.jpg"
        if sl in credits and os.path.exists(os.path.join(ROOT, file)) and not a.force:
            print(f"= {tr}: already have a photo"); continue
        term = ALIASES.get(en, en)
        names = {en.lower(), term.lower()}
        best = None
        for q in (f"{term} Turkey", f"{term} Türkiye", term):
            try:
                pages = search(q, a.width)
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                print(f"! {tr}: search failed ({e})"); pages = []
            time.sleep(0.4)
            for p in pages:
                r = score(p, names, a.allow_by)
                if r and (best is None or r[0] > best[0]):
                    best = r + (p,)
            if best and best[0] >= 6:
                break
        if not best:
            print(f"- {tr}: no public-domain/CC0 photo found"); missing.append(tr); continue
        sc, kind, ii, meta, page = best
        author = strip_html(meta.get("Artist", {}).get("value")) or "Unknown"
        lic = strip_html(meta.get("LicenseShortName", {}).get("value")) or ""
        info = {"file": file, "author": author[:120], "license": lic,
                "source": ii.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_")))}
        print(f"+ {tr}: {page['title']}  [{lic}, score {sc:.1f}]")
        if a.dry_run:
            continue
        try:
            data = http_bytes(ii.get("thumburl") or ii["url"])
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"! {tr}: download failed ({e})"); missing.append(tr); continue
        with open(os.path.join(ROOT, file), "wb") as f:
            f.write(data)
        credits[sl] = info
        time.sleep(0.4)

    if not a.dry_run:
        body = json.dumps(credits, ensure_ascii=False, indent=1, sort_keys=True)
        with open(cred_path, "w", encoding="utf-8") as f:
            f.write("/* Photo credits. Generated by tools/fetch_images.py - do not edit by hand. */\n"
                    f"window.MEVSIMI_IMAGES={body};\n")
    print(f"\nDone. {len(credits)} photos in credits.js; {len(missing)} without a safe photo.")
    if missing:
        print("Without photo (emoji placeholder stays):", ", ".join(missing))


if __name__ == "__main__":
    main()
