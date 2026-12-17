# Yedi Mevsim Yeşil (YMY) – project notes

(Renamed on 2026-12-17 from the working title "Yedi Mevsim Yeşil". The folder name `mevsimi` and the localStorage keys `mevsimi.*` were kept on purpose so saved settings and drafts keep working.)

Bilingual (Turkish / English) seasonal fruit and vegetable calendar for Türkiye, built as an offline-capable web app (PWA). Last updated: 2026-12-17.

**Origin of the idea.** The user studied "GrünZeit" (a German seasonal calendar APK from the Verbraucherzentrale Schleswig-Holstein, file `gr-nzeit-1-0-7.apk` in the parent folder) and wanted the same concept for Turkey. Yedi Mevsim Yeşil is an original app: no text, data, images or branding were copied from GrünZeit. Keep it that way.

## Files

| File | Purpose |
|---|---|
| `index.html` | The app: calendar view, A to Z search, info page, region filter, TR/EN switch. Also routes `#admin` to `admin.html` in an overlay. |
| `admin.html` | Admin table to edit the data (month grid, regions, CSV import/export, copy/download data.js). |
| `data.js` | **The data** (`window.MEVSIMI_DATA`). One object per product. Replace this file to publish new data. |
| `images/` | Product photos and `credits.js` (photo credits). `tools/fetch_images.py` fills them. |
| `sw.js` | Service worker (stale-while-revalidate, cache name `ymy-v6`; bump the version when files change). |
| `manifest.webmanifest`, `icon.svg`, `icon-192.png`, `icon-512.png` | PWA manifest and icons. |

## Data format (`data.js`)

```js
{n:"Elma", e:"Apple", k:"m", o:[[9,11]], s:[[12,6]], r:["ma","eg"]}
```

- `n` Turkish name, `e` English name.
- `k` kind: `m` fruit, `s` vegetable, `l` salad, `o` herbs.
- Month ranges `[start,end]` (1 to 12, may wrap past December, e.g. `[11,3]`):
  `o` open field, `c` unheated protected cultivation, `s` stored, `h` heated greenhouse.
- `r` (optional) regions where it grows; omit = everywhere. Codes: `ma` Marmara, `eg` Aegean, `ak` Mediterranean, `kd` Black Sea, `ic` Central Anatolia, `do` Eastern Anatolia, `gd` Southeastern Anatolia.

## How the app works

- Ratings: open field = green (very low climate impact), protected or stored = yellow (low to medium), heated greenhouse = red (high). Priority order when several origins overlap in a month: open, protected, stored, heated.
- Region shifts apply to **open-field** ranges only (start shift, end shift in months): Mediterranean (-1,+1), Southeastern (-1,0), Black Sea / Central / Eastern Anatolia (+1,0 / +1,0 / +1,-1), Marmara and Aegean (0,0). Ranges covering all 12 months are not shifted. Defined in `REGIONS` in `index.html`.
- Language: defaults to the browser language (Turkish if it starts with `tr`, otherwise English); stored in `localStorage` key `mevsimi.lang`. Region: `mevsimi.region`.
- Admin preview: "Apply on this device" stores the edited data in `localStorage` key `mevsimi.data`, which the app prefers over `data.js`. "Reset" in the admin clears it. Admin drafts: `mevsimi.admin.draft`.
- CSV format (admin export/import): separator `;`, UTF-8 with BOM; columns `ad_tr;name_en;tur;bolgeler;01_Jan…12_Dec`; each month cell holds letters **A** open, **Ö** protected, **D** stored, **S** heated (e.g. `AD`).

## Product photos

**Current state (test):** `images/*.jpg` are generated test illustrations (`tools/make_test_images.py`, original drawings, CC0, tagged "test image") so the app can be tested with pictures. To use a real photo, save it as `images/<same file name>.jpg` and edit its entry in `images/credits.js` (author, license, source). The generator never overwrites an entry whose author is not "Test illustration (generated)".

- The app shows a photo per product when `images/credits.js` lists one (`window.MEVSIMI_IMAGES`, keyed by a slug of the Turkish name; same slug function in `index.html` and `tools/fetch_images.py`). Otherwise it shows an emoji placeholder. Photo credits are shown in the product dialog and on the Info page.
- `tools/fetch_images.py` searches Wikimedia Commons and accepts only **Public Domain / CC0** (add `--allow-by` for CC BY / CC BY-SA, which require attribution, shown in the app). Keyword matching is unreliable (it picked an Apple Store for "apple" and a turkey-meat dish for "tomato"), so use the **review-first workflow**: `py tools/fetch_images.py --candidates 4` downloads small previews to `images/candidates/` (git-ignored) with a contact sheet `index.html`; look at them, then `py tools/fetch_images.py --choose "elma=2,domates=1"` copies the chosen ones to `images/<slug>.jpg` and writes `images/credits.js`. Other options: `--only "Elma,Armut"`, `--dry-run`. Wikimedia rate-limits (HTTP 429): the script waits and retries; a full run takes a while.
- Network: `commons.wikimedia.org` (search) is reachable from the Claude workspace, but `upload.wikimedia.org` (the image files) is blocked unless the user allows it in claude.ai settings > Capabilities. With it allowed, Claude can download candidates and look at them itself before choosing.
- The Claude workspace cannot reach Wikimedia, Unsplash or Pixabay (network allowlist), so the script must run on the user's own computer. Then commit `images/` and push.
- Never add photos taken from random websites or Google Images; only photos with a verified free license, or the user's own.

## Data caveat (important)

The 67 products and their seasons were written from general knowledge of Turkish growing seasons. No official month-by-month Turkish source was found. The Info page says the values are approximate. They should be reviewed against a local source (provincial agriculture directorate, chamber of agriculture) before the app is promoted.

## Hosting

- Claude artifact (private/public setting is controlled by the user on claude.ai): https://claude.ai/artifact/FiGfVDWLvg3wPj2KrHhEFx, slug `772316bd-03a7-444d-9712-72891e4fd217`. Admin at the same URL with `#admin`. The sandbox blocks downloads and service workers there, so use the **Copy data.js** button, and offline install does not work there.
- To publish an update to the artifact: republish the changed files with the artifact tool, passing the current version as `base_version`. If the artifact is public, also pass `shared_live: "public"` and `artifact_title: "Yedi Mevsim Yeşil"`.
- For a real installable PWA, host this folder over HTTPS (GitHub Pages, Netlify, Cloudflare Pages). Those hosts normally serve `admin.html` at `/admin`; not yet tested.
- Android APK: not built. Options: wrap with Capacitor or PWABuilder.

## Testing (what was verified)

Headless Chrome (Playwright, `/usr/bin/google-chrome`, `--no-sandbox`) checked: TR/EN switch in both locales, region filter, A to Z search, detail dialog, admin round trip of the data, edit and apply to app, CSV export and re-import, validation of empty names, `#admin` route open and close. No errors in the console. Not yet tested on a real phone or on a real host.

## Ideas / next steps

- Review and correct the data with a Turkish source.
- Host on HTTPS and test install, offline mode and `/admin`.
- Optional: build an Android APK (Capacitor or PWABuilder).
- Optional: per-region product data instead of simple month shifts; product photos (must be original or properly licensed); share button; "this month" home screen widget.

---

## Özet (Türkçe)

Yedi Mevsim Yeşil (YMY), Türkiye için Türkçe/İngilizce mevsim meyve ve sebze takvimidir. Veri `data.js` dosyasındadır; `admin.html` ile düzenlenir. Dönemler yaklaşık değerlerdir ve yayından önce yerel bir kaynakla kontrol edilmelidir.

## خلاصه (فارسی)

Yedi Mevsim Yeşil (YMY) یک اپ دو زبانه (ترکی/انگلیسی) برای تقویم فصلی میوه و سبزی ترکیه است. داده‌ها در `data.js` هستند و با `admin.html` ویرایش می‌شوند. زمان‌ها تقریبی‌اند و قبل از انتشار باید با یک منبع محلی بررسی شوند.
