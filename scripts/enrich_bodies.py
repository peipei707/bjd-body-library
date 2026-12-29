#!/usr/bin/env python3
"""Enrich BJD/MJD bodies with live anthropometric measurements & clean naked-body photos.

1. Reads all entries in data/raw/*.json
2. Applies curated official anthropometric specs from data/body_specs_curated.json
3. For entries whose source URL is on supported measurement hubs (ACBJD, LegendDoll,
   DenverDoll, BJDivas, Obitsu, MYOU), fetches live cm measurements (Height, Neck,
   Shoulder, Chest, Waist, Hip, Arm, Leg, Foot, Price) and updates specs when found.
4. For entries WITHOUT verified local images in images/<id>/, fetches clean product
   photos (filtering out banners, logos, watermarks, icons, tiny images), saves them
   under images/<id>/, and skips touching any entry that already has manually verified
   local images.
5. Writes normalized data/bodies.json (used by build_site.py).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import time
import urllib.parse
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
CURATED_SPECS = ROOT / "data" / "body_specs_curated.json"
BRANDS_PATH = ROOT / "data" / "brands.json"
BODIES_JSON = ROOT / "data" / "bodies.json"
IMG_DIR = ROOT / "images"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
USD_TO_CNY = 7.15

SIZE_ORDER = ["叔叔体", "三分", "大四分", "四分", "六分", "八分", "十二分", "其他"]

BAD_IMG_PAT = re.compile(
    r"logo|icon|banner|button|sprite|avatar|favicon|placeholder|loading|"
    r"payment|paypal|visa|mastercard|cart|arrow|share|footer|header|"
    r"freeship|dot_green|fomatop|spacer|blank|pixel|badge|sale_tag|watermark|notice|wechat|qr",
    re.I,
)

SPEC_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("height_no_head_cm", re.compile(r"height\s*\(?\s*without\s+head\s*\)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("neck_cm", re.compile(r"(?:girth\s+of\s+neck|neck\s*(?:circumference|size|girth)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("shoulder_cm", re.compile(r"(?:width\s+of\s+shoulders?|shoulder\s*(?:width)?(?:\s*\([^)]*\))?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("chest_cm", re.compile(r"(?:girth\s+of\s+chest|chest\s*(?:circumference|size)?|bust)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("waist_cm", re.compile(r"(?:girth\s+of\s+waist|waist\s*(?:circumference|size)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("hip_cm", re.compile(r"(?:girth\s+of\s+hips?|hips?\s*(?:circumference|size)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("arm_cm", re.compile(r"(?:length\s+of\s+arm|arm\s*length)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("leg_cm", re.compile(r"(?:length\s+of\s+leg|leg\s*length)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("thigh_cm", re.compile(r"(?:girth\s+of\s+thigh|thigh\s*(?:circumference|width)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
    ("foot_cm", re.compile(r"(?:foot\s*length|length\s+of\s+foot|feet\s*length)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm", re.I)),
]


def size_class_from_height(h: float | None) -> str:
    if h is None:
        return "其他"
    if h >= 68:
        return "叔叔体"
    if h >= 55:
        return "三分"
    if h >= 48:
        return "大四分"
    if h >= 38:
        return "四分"
    if h >= 24:
        return "六分"
    if h >= 15:
        return "八分"
    if h >= 10:
        return "十二分"
    return "其他"


def parse_measurements(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for key, pat in SPEC_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                val = round(float(m.group(1)), 1)
                if 1.0 <= val <= 120.0:
                    out[key] = val
            except ValueError:
                pass
    return out


def parse_price_usd(text: str) -> int | None:
    for m in re.finditer(r"(?:US)?\$\s*([\d,]+(?:\.\d{1,2})?)", text):
        try:
            v = float(m.group(1).replace(",", ""))
            if 15 <= v <= 3000:
                return round(v)
        except ValueError:
            pass
    return None


def extract_clean_body_images(soup: BeautifulSoup, base_url: str) -> list[str]:
    host = urllib.parse.urlparse(base_url).netloc.lower()
    raw: list[str] = []

    if "acbjd.com" in host:
        # ACBJD puts full-res naked body photos inside #productDescription and #productMainImage
        for im in soup.select("#productDescription img, #productMainImage img, #productAdditionalImages img"):
            src = im.get("src") or im.get("data-src") or ""
            if src and "bmz_cache" not in src:
                raw.append(src)
        for a in soup.select("#productMainImage a[href], #productAdditionalImages a[href]"):
            href = a.get("href") or ""
            if re.search(r"\.(?:jpe?g|png|webp)$", href, re.I):
                raw.append(href)
    elif "legenddoll.net" in host:
        for im in soup.select(".goods-gallery img, .swiper-slide img, .detail-content img, #gallery img, img[src*='cdn.legenddoll.net']"):
            src = im.get("data-original") or im.get("data-src") or im.get("src") or ""
            if src:
                raw.append(src)
    elif "denverdoll.com" in host or "bjdivas.com" in host:
        for im in soup.select(".woocommerce-product-gallery img, .wp-post-image"):
            src = im.get("data-large_image") or im.get("data-src") or im.get("src") or ""
            if src:
                raw.append(src)
    elif "obitsu.co.jp" in host:
        for im in soup.select("main img, .entry-content img, article img"):
            src = im.get("src") or ""
            if src:
                raw.append(src)
    else:
        for meta in soup.select("meta[property='og:image'], meta[name='twitter:image']"):
            if meta.get("content"):
                raw.append(meta["content"])
        for im in soup.select("main img, .product img, article img"):
            src = im.get("data-src") or im.get("src") or ""
            if src:
                raw.append(src)

    out, seen = [], set()
    for u in raw:
        u = urllib.parse.urljoin(base_url, u.strip())
        if not u.startswith(("http://", "https://")):
            continue
        if not re.search(r"\.(?:jpe?g|png|webp)(?:$|\?)", u, re.I):
            continue
        if BAD_IMG_PAT.search(u):
            continue
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def download_verified_images(session: requests.Session, entry_id: str, urls: list[str], base_url: str, limit: int = 3) -> list[dict]:
    dest_dir = IMG_DIR / entry_id
    saved: list[dict] = []
    seen_hashes: set[str] = set()
    for u in urls:
        if len(saved) >= limit:
            break
        try:
            r = session.get(u, headers={"Referer": base_url}, timeout=15)
            if r.status_code != 200 or len(r.content) < 15000:
                continue
            digest = hashlib.md5(r.content).hexdigest()
            if digest in seen_hashes:
                continue
            with Image.open(io.BytesIO(r.content)) as im:
                w, h = im.size
                if min(w, h) < 240:
                    continue
                # Skip extreme wide banners (aspect > 2.4)
                if w / max(h, 1) > 2.4:
                    continue
                ext = "webp"
                dest_dir.mkdir(parents=True, exist_ok=True)
                idx = len(saved) + 1
                fn = dest_dir / f"{idx:02d}.{ext}"
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGB")
                im.thumbnail((1000, 1400), Image.Resampling.LANCZOS)
                im.save(fn, format="WEBP", quality=84, method=4)
                seen_hashes.add(digest)
                saved.append({
                    "view": "正面" if idx == 1 else "细节",
                    "part": "全身",
                    "url": f"images/{entry_id}/{fn.name}",
                })
        except Exception:
            continue
        time.sleep(0.35)
    return saved


def scrape_body_page(session: requests.Session, url: str, need_images: bool, entry_id: str) -> tuple[dict, int | None, list[dict]]:
    host = urllib.parse.urlparse(url).netloc.lower()
    allowed_hosts = ("acbjd.com", "legenddoll.net", "denverdoll.com", "bjdivas.com", "obitsu.co.jp", "myou-doll.com")
    if not any(h in host for h in allowed_hosts):
        return {}, None, []
    try:
        r = session.get(url, timeout=14)
        if r.status_code != 200 or len(r.content) < 2000:
            return {}, None, []
        soup = BeautifulSoup(r.text, "html.parser")
        main = soup.select_one("#productDescription, .woocommerce-tabs, .product-detail, main, body") or soup
        text = re.sub(r"\s+", " ", main.get_text(" ")).strip()
        specs = parse_measurements(text)
        price_el = soup.select_one("#productPrices, .price, .woocommerce-Price-amount")
        price_usd = parse_price_usd(price_el.get_text(" ") if price_el else text[:1200])
        views = []
        if need_images:
            imgs = extract_clean_body_images(soup, url)
            if imgs:
                views = download_verified_images(session, entry_id, imgs, url, limit=3)
        return specs, price_usd, views
    except Exception:
        return {}, None, []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Also scrape live dealer pages for missing cm specs & images")
    args = ap.parse_args()

    curated = json.loads(CURATED_SPECS.read_text(encoding="utf-8")) if CURATED_SPECS.exists() else {}
    brands = json.loads(BRANDS_PATH.read_text(encoding="utf-8")) if BRANDS_PATH.exists() else {}
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"})

    entries: dict[str, dict] = {}
    live_hits = 0
    new_img_bodies = 0

    for rf in sorted(RAW_DIR.glob("*.json")):
        data = json.loads(rf.read_text(encoding="utf-8"))
        changed = False
        for e in data:
            eid = e.get("id")
            if not eid or not e.get("brand"):
                continue
            # Clean known bad external placeholder images (like iplehouse fomatop.png)
            clean_views = []
            for v in e.get("views") or []:
                u = (v or {}).get("url") or ""
                if u.startswith("images/"):
                    if (ROOT / u).is_file():
                        clean_views.append(v)
                    else:
                        changed = True
                elif u.startswith("http") and not BAD_IMG_PAT.search(u):
                    clean_views.append(v)
                else:
                    changed = True
            if clean_views != (e.get("views") or []):
                e["views"] = clean_views
                changed = True

            has_local_img = any(v["url"].startswith("images/") for v in e.get("views") or [])

            # Merge curated anthropometric specs
            cur = curated.get(eid) or {}
            specs = dict(cur.get("specs") or {})
            specs.update(e.get("specs") or {})
            e["specs"] = specs
            if not e.get("price_cny") and cur.get("price_cny"):
                e["price_cny"] = cur["price_cny"]
            if not e.get("availability") and cur.get("availability"):
                e["availability"] = cur["availability"]
            if not e.get("hybrid_notes") and cur.get("hybrid_notes"):
                e["hybrid_notes"] = cur["hybrid_notes"]

            # Live scrape supported dealer pages if requested
            src_url = ((e.get("source") or {}).get("url") or "").strip()
            if args.live and src_url.startswith("http") and (not has_local_img or not specs.get("neck_cm")):
                scraped_specs, scraped_usd, scraped_views = scrape_body_page(session, src_url, not has_local_img, eid)
                if scraped_specs:
                    e["specs"] = {**specs, **scraped_specs}
                    e["spec_source"] = "scraped"
                    live_hits += 1
                if scraped_usd and not e.get("price_usd"):
                    e["price_usd"] = scraped_usd
                    if not e.get("price_cny"):
                        e["price_cny"] = round(scraped_usd * USD_TO_CNY)
                if scraped_views and not has_local_img:
                    e["views"] = scraped_views
                    changed = True
                    new_img_bodies += 1
                time.sleep(0.7)

            # Fix missing height_cm for a few legacy entries where height_no_head_cm exists
            if e.get("height_cm") is None and e["specs"].get("height_no_head_cm"):
                e["height_cm"] = round(e["specs"]["height_no_head_cm"] * 1.15, 1)
            if isinstance(e.get("height_cm"), (int, float)):
                e["height_cm"] = round(float(e["height_cm"]), 1)
                e["size_class"] = size_class_from_height(e["height_cm"])
            elif e.get("size_class") not in SIZE_ORDER:
                e["size_class"] = "其他"

            # Ensure brand metadata consistency
            binfo = brands.get(e["brand"])
            if binfo:
                e.setdefault("brand_cn", binfo.get("cn", e["brand"]))
                e.setdefault("country", binfo.get("country", ""))

            entries[eid] = e

        if changed:
            rf.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    out = sorted(
        entries.values(),
        key=lambda x: (SIZE_ORDER.index(x.get("size_class", "其他")), x["brand"].lower(), -(x.get("height_cm") or 0)),
    )
    BODIES_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with_neck = sum(1 for x in out if (x.get("specs") or {}).get("neck_cm"))
    with_img = sum(1 for x in out if any(v["url"].startswith("images/") for v in x.get("views") or []))
    print(f"Bodies: {len(out)} | Brands: {len({x['brand'] for x in out})} | With neck_cm: {with_neck} | Local imgs: {with_img} (live_specs={live_hits}, new_img_bodies={new_img_bodies})")


if __name__ == "__main__":
    main()
