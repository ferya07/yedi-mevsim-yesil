#!/usr/bin/env python3
"""
Fetch license-safe photos for the products in data.js from Wikimedia Commons.

IMPORTANT: matching photos by keywords is unreliable (it once picked an Apple Store for
"apple"). So the safe workflow is REVIEW FIRST, then choose:

  1) Collect candidates (downloads a few small previews per product, no final choice):
        py tools/fetch_images.py --candidates 4
     Then open images/candidates/index.html in your browser and look at them.

  2) Choose the right ones by number (product slug = file name without .jpg):
        py tools/fetch_images.py --choose "elma=2,domates=1,kiraz=3"
     This copies those previews to images/<slug>.jpg and writes images/credits.js.

  (Without options the script picks the top match automatically - only use that for a
   quick test and check every photo afterwards.)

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
  --candidates N        collect N preview candidates per product for manual review
  --choose "a=2,b=1"    finalize chosen candidates (slug=number)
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
# Words that mean the photo is NOT of the product itself (checked in title + description)
NEG_RE = re.compile(r"\b(blossoms?|flowers?|flowering|trees?|trap|traps|pests?|moth|insects?|larva|larvae|disease|"
                    r"leaf|leaves|seedlings?|saplings?|seeds?|jam|juice|cake|pie|soup|recipe|tractor|machine|"
                    r"nursery|bees?|beetle|aphid|fungus|mold|mould|rot|rotten|sticker|label|packag\w*)\b", re.I)
OK_LICENSE = ("cc0", "public domain", "pdm", "pd-")
BY_LICENSE = ("cc by", "cc-by")


PAUSE = 1.5  # seconds between requests; Wikimedia asks bots to be gentle


def _open(url, timeout):
    """GET with retries: honours Retry-After on HTTP 429/503 and backs off."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 5:
                try:
                    wait = int(e.headers.get("Retry-After") or 0)
                except ValueError:
                    wait = 0
                wait = min(max(wait, 10 * 2 ** attempt), 120)
                print(f"  (Wikimedia asked to slow down, waiting {wait}s...)", flush=True)
                time.sleep(wait)
                continue
            raise
    raise urllib.error.URLError("too many retries")


def http_json(params):
    return json.loads(_open(API + "?" + urllib.parse.urlencode(params), 30))


def http_bytes(url):
    return _open(url, 60)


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
    # the product's name (singular or plural) must be in the file title or its categories
    if not any(n and re.search(r"\b" + re.escape(n) + r"(s|es)?\b", title + " " + cats) for n in names):
        return None
    if NEG_RE.search(title) or NEG_RE.search(desc[:200]):
        return None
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


def find(tr, en, allow_by, width, limit):
    """Return up to `limit` scored candidates (best first) for one product."""
    term = ALIASES.get(en, en)
    names = {en.lower(), term.lower(), tr.lower()}
    found, failed = {}, False
    for q in (f"{term} Turkey", f"{term} Türkiye", term):
        try:
            pages = search(q, width)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            print(f"! {tr}: search failed ({e})"); pages = []; failed = True
        time.sleep(PAUSE)
        for p in pages:
            r = score(p, names, allow_by)
            if r and p["title"] not in found:
                found[p["title"]] = r + (p,)
        if found and max(v[0] for v in found.values()) >= 6:
            break
    ranked = sorted(found.values(), key=lambda v: -v[0])[:limit]
    return ranked, failed


def info_of(cand):
    sc, kind, ii, meta, page = cand
    return {"title": page["title"],
            "author": (strip_html(meta.get("Artist", {}).get("value")) or "Unknown")[:120],
            "license": strip_html(meta.get("LicenseShortName", {}).get("value")) or "",
            "source": ii.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_"))),
            "thumb": ii.get("thumburl") or ii["url"], "score": round(sc, 1)}


def load_credits(path):
    if os.path.exists(path):
        m = re.search(r"MEVSIMI_IMAGES=(\{.*\});", open(path, encoding="utf-8").read(), re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except ValueError:
                pass
    return {}


def save_credits(path, credits):
    body = json.dumps(credits, ensure_ascii=False, indent=1, sort_keys=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("/* Photo credits. Generated by tools/fetch_images.py - do not edit by hand. */\n"
                f"window.MEVSIMI_IMAGES={body};\n")


def esc(x):
    return (x or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--allow-by", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--candidates", type=int, metavar="N"); ap.add_argument("--choose")
    a = ap.parse_args()

    img_dir = os.path.join(ROOT, "images"); os.makedirs(img_dir, exist_ok=True)
    cand_dir = os.path.join(img_dir, "candidates")
    cred_path = os.path.join(img_dir, "credits.js")
    credits = load_credits(cred_path)

    # ---- step 2: finalize chosen candidates -------------------------------------
    if a.choose:
        meta_path = os.path.join(cand_dir, "candidates.json")
        if not os.path.exists(meta_path):
            sys.exit("Run with --candidates N first.")
        cands = json.load(open(meta_path, encoding="utf-8"))
        import shutil
        for pair in a.choose.split(","):
            sl, _, num = pair.strip().partition("=")
            try:
                c = cands[sl][int(num) - 1]
            except (KeyError, ValueError, IndexError):
                print(f"! {pair}: no such candidate"); continue
            shutil.copyfile(os.path.join(cand_dir, c["file"]), os.path.join(img_dir, sl + ".jpg"))
            credits[sl] = {"file": f"images/{sl}.jpg", "author": c["author"], "license": c["license"], "source": c["source"]}
            print(f"+ {sl}: candidate {num} ({c['title']}, {c['license']})")
        save_credits(cred_path, credits)
        print(f"Done. {len(credits)} photos in credits.js. You can delete images/candidates/ before committing.")
        return

    only = {x.strip().lower() for x in a.only.split(",")} if a.only else None
    products = read_products()
    if not products:
        sys.exit("No products found in data.js")
    missing, errors, allc = [], [], {}
    limit = a.candidates or 1
    if a.candidates:
        os.makedirs(cand_dir, exist_ok=True)
    for tr, en in products:
        if only and tr.lower() not in only:
            continue
        sl = slug(tr)
        if not a.candidates and sl in credits and os.path.exists(os.path.join(ROOT, f"images/{sl}.jpg")) and not a.force:
            print(f"= {tr}: already have a photo"); continue
        ranked, failed = find(tr, en, a.allow_by, a.width if not a.candidates else 400, limit)
        if not ranked:
            if failed:
                print(f"? {tr}: search error - run the script again later"); errors.append(tr)
            else:
                print(f"- {tr}: no suitable photo found"); missing.append(tr)
            continue
        infos = [info_of(c) for c in ranked]
        for k, inf in enumerate(infos, 1):
            print(f"+ {tr} #{k}: {inf['title']} [{inf['license']}, score {inf['score']}]")
        if a.dry_run:
            continue
        saved = []
        for k, inf in enumerate(infos, 1):
            try:
                data = http_bytes(inf["thumb"])
            except (urllib.error.URLError, TimeoutError) as e:
                print(f"! {tr} #{k}: download failed ({e})"); errors.append(tr); continue
            name = f"{sl}-{k}.jpg" if a.candidates else f"{sl}.jpg"
            with open(os.path.join(cand_dir if a.candidates else img_dir, name), "wb") as f:
                f.write(data)
            inf["file"] = name; saved.append(inf)
            time.sleep(PAUSE)
        if a.candidates:
            allc[sl] = saved
        elif saved:
            credits[sl] = {"file": f"images/{sl}.jpg", "author": saved[0]["author"], "license": saved[0]["license"], "source": saved[0]["source"]}

    if a.candidates and not a.dry_run:
        meta_path = os.path.join(cand_dir, "candidates.json")
        old = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else {}
        old.update(allc)
        json.dump(old, open(meta_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        rows = []
        for sl, lst in sorted(old.items()):
            cells = "".join(f'<figure><img src="{esc(c["file"])}" loading="lazy"><figcaption><b>#{k}</b> {esc(c["license"])}<br>{esc(c["title"])}<br>by {esc(c["author"])}</figcaption></figure>' for k, c in enumerate(lst, 1))
            rows.append(f'<section><h2>{esc(sl)}</h2><div class="r">{cells}</div></section>')
        open(os.path.join(cand_dir, "index.html"), "w", encoding="utf-8").write(
            '<!DOCTYPE html><meta charset="utf-8"><title>Photo candidates</title><style>body{font:14px system-ui;margin:20px}.r{display:flex;gap:12px;flex-wrap:wrap}figure{margin:0;width:230px}img{width:230px;height:160px;object-fit:cover;border-radius:8px}figcaption{font-size:12px;color:#444}h2{margin:24px 0 6px}</style><h1>Photo candidates</h1><p>Look at the photos, then run: py tools/fetch_images.py --choose "elma=2,domates=1"</p>' + "".join(rows))
        print("\nOpen images/candidates/index.html to review, then run --choose.")
    elif not a.dry_run:
        save_credits(cred_path, credits)
    print(f"\nDone. {len(missing)} without a suitable photo, {len(errors)} search/download errors.")
    if missing:
        print("Without photo (emoji placeholder stays):", ", ".join(missing))
    if errors:
        print("Errors (just run the script again, finished ones are skipped):", ", ".join(sorted(set(errors))))


if __name__ == "__main__":
    main()
