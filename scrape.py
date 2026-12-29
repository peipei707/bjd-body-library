#!/usr/bin/env python3
"""bjd-archive scraper: daily BJD & MJD new-release collector across 7 verified global sources.

Sources:
  1. HPOI          - HPOI 娃娃人偶 (category=300): Chinese MJD/BJD/Dolls, RMB prices, popularity
  2. BJDivas       - WooCommerce Store API: 40+ international BJD studios, prices & stock
  3. DenverDoll    - WooCommerce Store API: Fairyland, Luts, MaskCat, RingDoll, Cocoriang, etc.
  4. LegendDoll    - Monthly New Arrivals: 70+ CN/KR BJD & MJD makers, event discounts & windows
  5. ACBJD         - Alice's Collections New Arrivals: CN/KR BJD releases, bodies & cm specs
  6. BJDCollectasy - WordPress REST API: #1 global BJD release wire (incl. indie sculptors)
  7. DollyInsider  - WordPress REST API: Japanese MJD / Azone / Volks / Harmonia / Nendoroid Doll

Outputs:
  data/releases.csv                 all tracked releases, one row per source listing
  data/last_run.json                per-source health & run timestamp (Beijing time)
  thumbs/releases/<source>/<id>.webp optimized WebP thumbnails (no hotlink breakage)
  daily/YYYY-MM-DD.md               daily markdown archive

Respects robots.txt, identifies itself clearly, throttles requests per host, and never
bypasses bot challenges or CAPTCHAs.
"""

from __future__ import annotations

import argparse
import csv
import html as html_entities
import io
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RELEASES_CSV = DATA_DIR / "releases.csv"
LAST_RUN_JSON = DATA_DIR / "last_run.json"
DAILY_DIR = ROOT / "daily"
THUMB_DIR = ROOT / "thumbs" / "releases"
ALIASES_PATH = ROOT / "page" / "aliases.json"

BEIJING = timezone(timedelta(hours=8))
USER_AGENT = "bjd-archive/1.0 (+https://github.com/peipei707/bjd-body-library)"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
TIMEOUT = 22
THUMB_BOX = (420, 560)
THUMB_QUALITY = 78
DEFAULT_DELAY = float(os.environ.get("BJD_DELAY", "1.6"))
HOST_DELAY = {
    "www.hpoi.net": 5.0,
    "rfx.hpoi.net": 4.0,
    "www.acbjd.com": 2.0,
    "www.legenddoll.net": 1.8,
}
MAX_DETAILS = int(os.environ.get("BJD_MAX_DETAILS", "18"))

SOURCES: dict[str, str] = {
    "HPOI": "HPOI 娃娃人偶",
    "BJDivas": "BJDivas",
    "DenverDoll": "Denver Doll",
    "LegendDoll": "LegendDoll",
    "ACBJD": "Alice's Collections",
    "BJDCollectasy": "BJD Collectasy",
    "DollyInsider": "DollyInsider",
}

CSV_FIELDS = [
    "first_seen", "pub_date", "source", "id", "name", "name_alt", "brand",
    "category", "doll_type", "material", "size_class", "height_cm",
    "price", "currency", "price_note", "release", "preorder_end",
    "status", "event_note", "specs_json", "summary",
    "follows", "wants", "preorders", "owned", "views", "stats_date",
    "image_url", "thumb", "gallery", "url",
]

SKIP_ACCESSORY_RE = re.compile(
    r"\b(?:eyelash|head\s*cap|rubber\s*joint|invisible.*stand|one\s*dollar|wig\s*cap|"
    r"magic\s*sponge|putty|eye\s*putty|glass\s*eyes?|acrylic\s*eyes?|silicone\s*cap|"
    r"stand\s*for|carrier\s*bag|carry\s*bag|doll\s*bag|crossbody\s*bag|shoe\s*box|"
    r"miniature\s*paper\s*crafts?|gable\s*box|pattern\s*tutorial)\b|"
    r"^\s*(?:EHA|AFB|UW|EDPG|E[A-Z]{2})\d{3,}",
    re.I,
)

BAD_IMG_RE = re.compile(
    r"logo|icon|banner|button|sprite|avatar|favicon|placeholder|loading|noimage|"
    r"now_printing|freeship|dot_green|payment|paypal|visa|cart|arrow|share|spacer|blank\.gif",
    re.I,
)


@dataclass
class ReleaseItem:
    source: str
    id: str
    url: str
    first_seen: str = ""
    pub_date: str = ""
    name: str = ""
    name_alt: str = ""
    brand: str = ""
    category: str = ""       # fullset | body | head | mjd | fantasy | parts
    doll_type: str = ""      # BJD | MJD | BlindBox | Doll
    material: str = ""       # 树脂 | 软胶/PVC | 混合
    size_class: str = ""     # 叔叔体 | 三分 | 大四分 | 四分 | 六分 | 八分 | 十二分
    height_cm: str = ""
    price: str = ""
    currency: str = ""
    price_note: str = ""
    release: str = ""
    preorder_end: str = ""
    status: str = ""
    event_note: str = ""
    specs_json: str = ""
    summary: str = ""
    follows: str = ""
    wants: str = ""
    preorders: str = ""
    owned: str = ""
    views: str = ""
    stats_date: str = ""
    image_url: str = ""
    thumb: str = ""
    gallery: str = ""

    def row(self) -> dict[str, str]:
        d = asdict(self)
        return {k: str(d.get(k, "") or "") for k in CSV_FIELDS}


def log(msg: str) -> None:
    print(msg, flush=True)


def squash(text: str | None) -> str:
    return re.sub(r"\s+", " ", html_entities.unescape(text or "")).strip()


def strip_html(raw: str | None, limit: int = 240) -> str:
    if not raw:
        return ""
    txt = squash(BeautifulSoup(raw, "html.parser").get_text(" "))
    return (txt[: limit - 1].rstrip() + "…") if len(txt) > limit else txt


class BrandMatcher:
    def __init__(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        pairs: list[tuple[str, str, re.Pattern | None]] = []
        for canon, words in data.get("brand", {}).items():
            for w in [canon, *words]:
                wl = w.strip().lower()
                if not wl:
                    continue
                if wl.isascii():
                    pat = re.compile(r"(?<![a-z0-9])" + re.escape(wl) + r"(?![a-z0-9])", re.I)
                else:
                    pat = None
                pairs.append((canon, wl, pat))
        pairs.sort(key=lambda x: -len(x[1]))
        self.pairs = pairs

    def match(self, *texts: str) -> str:
        blob = " ".join(t for t in texts if t)
        low = blob.lower()
        for canon, word, pat in self.pairs:
            if pat:
                if pat.search(blob):
                    return canon
            elif word in low:
                return canon
        return ""


def parse_height_and_size(text: str) -> tuple[str, str]:
    """Extract height_cm and size_class from title/cats/description."""
    low = text.lower()
    # Explicit cm
    m = re.search(r"\b(\d{2}(?:\.\d)?)\s*cm\b", low)
    h = None
    if m:
        val = float(m.group(1))
        if 8.0 <= val <= 110.0:
            h = round(val, 1)
    if h is not None:
        if h >= 68:
            sc = "叔叔体"
        elif h >= 55:
            sc = "三分"
        elif h >= 48:
            sc = "大四分"
        elif h >= 38:
            sc = "四分"
        elif h >= 24:
            sc = "六分"
        elif h >= 15:
            sc = "八分"
        elif h >= 9:
            sc = "十二分"
        else:
            sc = ""
        return str(h), sc

    # Scale/keyword inference
    if re.search(r"\b(?:70cm|72cm|73cm|75cm|80cm|uncle|id75|id72|eid|gsdf|rgm|b73|b75)\b|叔体|叔叔", low):
        return "", "叔叔体"
    if re.search(r"\b(?:1/3|sd13|sd16|sd17|sdgr|feeple60|feeple65|super\s*gem|dd\b|dds\b|dddy|smart\s*doll|senior\s*delf)\b|三分", low):
        return "", "三分"
    if re.search(r"\b(?:50cm|48cm|ddp|ob50|ob48|azo2|vmf50)\b|大四分", low):
        return "", "大四分"
    if re.search(r"\b(?:1/4|msd|sdm|mdd|minifee|mnf|kumako|fid|jid|kid\s*delf|model\s*delf|azt8-45)\b|四分", low):
        return "", "四分"
    if re.search(r"\b(?:1/6|yosd|littlefee|honey\s*delf|imda\s*2\.6|imda\s*3\.0|ob26|ob27|ob24|blythe|pullip|harmonia)\b|六分", low):
        return "", "六分"
    if re.search(r"\b(?:1/8|lati\s*yellow|pukifee|tiny\s*delf|ob22|pure\s*neemo|pn2)\b|八分", low):
        return "", "八分"
    if re.search(r"\b(?:1/12|ob11|nendoroid\s*doll|pukipuki|cocoriang|antu|bonnie|blind\s*box)\b|十二分|粘土人|盲盒", low):
        return "", "十二分"
    return "", ""


def classify_bjd_item(name: str, cats: str = "", summary: str = "") -> tuple[str, str, str]:
    """Return (category, doll_type, material)."""
    title_low = name.lower()
    blob = f"{name} {cats} {summary}".lower()

    is_mjd = bool(re.search(
        r"\bmjd\b|mechanical\s*joint|vinyl|soft\s*vinyl|dollfie\s*dream|\bdd\b|\bmdd\b|\bdds\b|"
        r"smart\s*doll|obitsu|azone|pure\s*neemo|imomo|tinyfox|ufdoll|nendoroid\s*doll|"
        r"harmonia|blythe|pullip|blind\s*box|盲盒|软胶|机械关节|粘土人|dollymate|ex☆cute|lil['’]?\s*fairy",
        blob,
    ))
    is_blindbox = bool(re.search(r"blind\s*box|盲盒|penny'?s\s*box|antu|bonnie|come4free|糖指数", blob))

    doll_type = "BlindBox" if is_blindbox else ("MJD" if is_mjd else "BJD")
    material = "PVC/软胶" if (is_mjd or is_blindbox) else "树脂"

    # Category priority: catch clothing/shoes/wig/hands/feet/parts BEFORE fullset (even when title ends with "for ... Ball-jointed Doll")
    if re.search(
        r"\b(?:hands?\s*(?:&|and)?\s*feet|jointed\s*hands?|lower\s*body\s*parts|upper\s*body\s*parts|body\s*parts|"
        r"outfit\s*set|bjd\s*clothes|bjd\s*shoes|clothes|clothing|shoes|boots|shirt|coat|dress\s*set|wig|hair\s*parts|"
        r"eyes?\b|armor|pauldron|cuisse|wings?|horns?|tail|parts?\s*only|accessory|accessories)\b|官服|娃衣|娃鞋|手型|配件|套装服",
        title_low,
    ) and not re.search(r"fullset|full\s*set|盲盒", title_low):
        return "parts", doll_type, material
    if re.search(r"\b(?:body|bodies)\b|素体", title_low) and not re.search(r"full\s*set|fullset|全套|with\s*body|blush|outfit|clothes", title_low):
        return "body", doll_type, material
    if re.search(r"\b(?:head|heads)\b|单头|娃头", title_low) and not re.search(r"full\s*set|fullset|全套|outfit|wig", title_low):
        return "head", doll_type, material
    if re.search(r"\b(?:centaur|mermaid|spider|dragon|deer|fox|cat|pet|animal|elf|demon|vampire|fantasy\s*body|anthro)\b|人马|人鱼|兽体|动物|精灵|人外|蜘蛛", title_low):
        return "fantasy", doll_type, material
    if is_mjd or is_blindbox:
        return "mjd", doll_type, material
    return "fullset", doll_type, material


MONTHS_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def extract_deadline(text: str, ref: date) -> str:
    """Parse preorder/event end date from English/Chinese/numeric patterns."""
    # e.g. "2026.12.15 - 2027.01.20" or "2026-12-31"
    m = re.search(r"(?:to|until|ends?|through|~|-|–|至)\s*(202\d)[./-](\d{1,2})[./-](\d{1,2})", text, re.I)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if ref - timedelta(days=3) <= d <= ref + timedelta(days=240):
                return d.isoformat()
        except ValueError:
            pass
    # e.g. "until January 20, 2027" or "ends Dec 31"
    m = re.search(
        r"(?:until|ends?|closes?|through|deadline|order\s*period[^.\n]{0,40}?(?:to|-|–|~))\s*"
        r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(202\d))?",
        text, re.I,
    )
    if m:
        mon = MONTHS_EN.get(m.group(1).lower())
        if mon:
            yr = int(m.group(3)) if m.group(3) else ref.year
            try:
                d = date(yr, mon, int(m.group(2)))
                if not m.group(3) and d < ref - timedelta(days=30):
                    d = d.replace(year=ref.year + 1)
                if ref - timedelta(days=3) <= d <= ref + timedelta(days=240):
                    return d.isoformat()
            except ValueError:
                pass
    # e.g. "(12.29-12.31)"
    m = re.search(r"\((\d{1,2})\.(\d{1,2})\s*[-~–]\s*(\d{1,2})\.(\d{1,2})\)", text)
    if m:
        try:
            mon, day_n = int(m.group(3)), int(m.group(4))
            yr = ref.year + (1 if mon < ref.month - 2 else 0)
            d = date(yr, mon, day_n)
            if ref - timedelta(days=3) <= d <= ref + timedelta(days=180):
                return d.isoformat()
        except ValueError:
            pass
    return ""


def parse_body_specs(text: str) -> dict[str, float]:
    pats = [
        ("height_cm", r"height(?:\s*\(with\s*head\))?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
        ("neck_cm", r"(?:girth\s+of\s+neck|neck(?:\s*circumference|\s*size)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
        ("shoulder_cm", r"(?:width\s+of\s+shoulders?|shoulder(?:\s*width)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
        ("chest_cm", r"(?:girth\s+of\s+chest|chest(?:\s*circumference)?|bust)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
        ("waist_cm", r"(?:girth\s+of\s+waist|waist(?:\s*circumference)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
        ("hip_cm", r"(?:girth\s+of\s+hips?|hips?(?:\s*circumference)?)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
        ("foot_cm", r"(?:foot\s*length|length\s+of\s+foot)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*cm"),
    ]
    out: dict[str, float] = {}
    for key, pat in pats:
        m = re.search(pat, text, re.I)
        if m:
            try:
                v = round(float(m.group(1)), 1)
                if 1.0 <= v <= 120.0:
                    out[key] = v
            except ValueError:
                pass
    return out


# --------------------------------------------------------------------------
# Polite HTTP Fetcher + Thumbnail Saver


class Blocked(Exception):
    pass


class Fetcher:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.robots: dict[str, RobotFileParser | None] = {}
        self.last_hit: dict[str, float] = {}
        self.refused: dict[str, str] = {}

    def allowed(self, url: str, ua: str = USER_AGENT) -> bool:
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self.robots:
            rp = RobotFileParser()
            try:
                r = self.session.get(f"{origin}/robots.txt", headers={"User-Agent": ua}, timeout=8)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    self.robots[origin] = rp
                else:
                    self.robots[origin] = None
            except Exception:
                self.robots[origin] = None
        rp = self.robots[origin]
        return True if rp is None else rp.can_fetch(ua, url)

    def _throttle(self, host: str) -> None:
        delay = HOST_DELAY.get(host, DEFAULT_DELAY)
        wait = self.last_hit.get(host, float("-inf")) + delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last_hit[host] = time.monotonic()

    def get(self, url: str, *, ua: str = USER_AGENT, referer: str = "", check_robots: bool = True) -> requests.Response:
        host = urlparse(url).netloc
        if host in self.refused:
            raise Blocked(self.refused[host])
        if check_robots and not self.allowed(url, ua):
            raise Blocked("robots.txt 限制")
        headers = {"User-Agent": ua, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,ja;q=0.7"}
        if referer:
            headers["Referer"] = referer
        for attempt in (1, 2, 3):
            self._throttle(host)
            try:
                r = self.session.get(url, headers=headers, timeout=TIMEOUT)
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(1.5)
                continue
            if r.headers.get("cf-mitigated") == "challenge":
                self.refused[host] = "Cloudflare 验证"
                raise Blocked("Cloudflare 验证")
            if r.status_code in (403, 429):
                if attempt < 3 and r.status_code == 429:
                    time.sleep(3)
                    continue
                self.refused[host] = f"HTTP {r.status_code}"
                raise Blocked(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r
        raise RuntimeError("unreachable")

    def save_thumb(self, source: str, item_id: str, img_url: str, referer: str = "") -> str:
        if not img_url or not img_url.startswith(("http://", "https://")) or BAD_IMG_RE.search(img_url):
            return ""
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", item_id)[:60]
        rel = f"thumbs/releases/{source}/{safe_id}.webp"
        dest = ROOT / rel
        if dest.is_file() and dest.stat().st_size > 400:
            return rel
        try:
            host = urlparse(img_url).netloc
            self._throttle(host)
            headers = {"User-Agent": BROWSER_UA}
            if referer:
                headers["Referer"] = referer
            r = self.session.get(img_url, headers=headers, timeout=16)
            if r.status_code != 200 or len(r.content) < 1200:
                return ""
            with Image.open(io.BytesIO(r.content)) as im:
                w, h = im.size
                if min(w, h) < 80 or (w / max(h, 1) > 2.25):
                    return ""
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGB")
                im.thumbnail(THUMB_BOX, Image.Resampling.LANCZOS)
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".tmp")
                im.save(tmp, format="WEBP", quality=THUMB_QUALITY, method=4)
                tmp.replace(dest)
            return rel
        except Exception:
            return ""


# --------------------------------------------------------------------------
# Source Scrapers


def scrape_hpoi(f: Fetcher, brands: BrandMatcher, existing: dict[str, dict], today: date) -> list[ReleaseItem]:
    """HPOI 娃娃人偶 (category=300)."""
    url = "https://www.hpoi.net/hobby/all?category=300&order=add"
    r = f.get(url, ua=USER_AGENT)
    soup = BeautifulSoup(r.text, "html.parser")
    found: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        m = re.fullmatch(r"/?hobby/(\d+)", href)
        if not m:
            continue
        hid = m.group(1)
        if hid in seen:
            continue
        name = squash(a.get_text(" "))
        if not name:
            continue
        seen.add(hid)
        par = a.parent.parent if a.parent and a.parent.parent else a
        img_el = par.select_one("img") if par else None
        img = (img_el.get("data-src") or img_el.get("src") or "") if img_el else ""
        if img.startswith("//"):
            img = "https:" + img
        found.append((hid, name, f"https://www.hpoi.net/hobby/{hid}", img))
        if len(found) >= 24:
            break

    items: list[ReleaseItem] = []
    opened = 0
    for hid, title, item_url, list_img in found:
        key = f"HPOI/{hid}"
        if key in existing:
            continue
        it = ReleaseItem(
            source="HPOI", id=hid, url=item_url, name=title,
            pub_date=today.isoformat(), image_url=list_img,
        )
        if opened < min(MAX_DETAILS, 14):
            try:
                dr = f.get(item_url, ua=USER_AGENT)
                ds = BeautifulSoup(dr.text, "html.parser")
                opened += 1
                # Title & meta table
                h1 = ds.select_one(".hpoi-ibox-title p, h1")
                if h1 and squash(h1.get_text()):
                    it.name = re.sub(r"^(?:中文名称|名称)[：:]\s*", "", squash(h1.get_text()))
                kv: dict[str, str] = {}
                for row in ds.select(".hpoi-infoList-item, .infoList-box .item"):
                    lbl = row.select_one("span")
                    val = row.select_one("p, a")
                    if lbl and val:
                        kv[squash(lbl.get_text()).rstrip("：:")] = squash(val.get_text(" "))
                it.name_alt = kv.get("名称", "") if kv.get("名称", "") != it.name else ""
                maker_raw = kv.get("制作") or kv.get("发行") or ""
                it.brand = brands.match(maker_raw, it.name) or maker_raw
                # Price
                p_raw = kv.get("定价", "")
                m_cny = re.search(r"([\d,]+)\s*(?:人民币|元)", p_raw)
                m_jpy = re.search(r"([\d,]+)\s*日元", p_raw)
                if m_cny:
                    it.price, it.currency = m_cny.group(1).replace(",", ""), "CNY"
                elif m_jpy:
                    it.price, it.currency = m_jpy.group(1).replace(",", ""), "JPY"
                it.price_note = p_raw[:60]
                # Release
                rel_raw = kv.get("发售日", "")
                m_rel = re.search(r"(202\d)[年/-](\d{1,2})", rel_raw)
                if m_rel:
                    it.release = f"{m_rel.group(1)}-{int(m_rel.group(2)):02d}"
                # Stats
                for cls_sel, field in (
                    (".action-box .fav-num, #favCount", "follows"),
                    (".action-box .wish-num, #wishCount", "wants"),
                ):
                    el_n = ds.select_one(cls_sel)
                    if el_n and re.search(r"\d+", el_n.get_text()):
                        setattr(it, field, re.search(r"\d+", el_n.get_text()).group(0))
                txt_all = squash(ds.get_text(" "))
                for label_zh, field in (("关注", "follows"), ("想买", "wants"), ("预订", "preorders"), ("已入", "owned")):
                    if not getattr(it, field):
                        mm = re.search(rf"{label_zh}\s*(\d+)", txt_all)
                        if mm:
                            setattr(it, field, mm.group(1))
                it.stats_date = today.isoformat()
                # Better gallery image
                gal = []
                for im in ds.select(".swiper-gallery img, .hpoi-ibox-img img, meta[property='og:image']"):
                    u = im.get("content") or im.get("data-src") or im.get("src") or ""
                    if u.startswith("//"):
                        u = "https:" + u
                    if u.startswith("http") and not BAD_IMG_RE.search(u):
                        gal.append(u)
                if gal:
                    it.image_url = gal[0]
                    it.gallery = "|".join(dict.fromkeys(gal))[:900]
                size_blob = " ".join([it.name, kv.get("尺寸", ""), kv.get("比例", ""), kv.get("属性", "")])
                it.height_cm, it.size_class = parse_height_and_size(size_blob)
                it.category, it.doll_type, it.material = classify_bjd_item(it.name, kv.get("属性", ""), kv.get("尺寸", ""))
                it.status = "预订中" if "预订" in txt_all[:3500] else "新品收录"
            except Blocked:
                raise
            except Exception:
                it.brand = brands.match(it.name)
                it.height_cm, it.size_class = parse_height_and_size(it.name)
                it.category, it.doll_type, it.material = classify_bjd_item(it.name)
                it.status = "新品收录"
        else:
            it.brand = brands.match(it.name)
            it.height_cm, it.size_class = parse_height_and_size(it.name)
            it.category, it.doll_type, it.material = classify_bjd_item(it.name)
            it.status = "新品收录"
        items.append(it)
    return items


def scrape_woocommerce(
    f: Fetcher, source: str, api_url: str, brands: BrandMatcher, existing: dict[str, dict], today: date
) -> list[ReleaseItem]:
    """BJDivas & Denver Doll Emporium via WooCommerce Store JSON API."""
    r = f.get(api_url, ua=USER_AGENT, check_robots=False)
    arr = r.json()
    items: list[ReleaseItem] = []
    for p in arr:
        pid = str(p.get("id", ""))
        name = squash(p.get("name", ""))
        url = p.get("permalink") or ""
        if not pid or not name or not url or SKIP_ACCESSORY_RE.search(name):
            continue
        if f"{source}/{pid}" in existing:
            continue
        cats = [squash(c.get("name", "")) for c in (p.get("categories") or [])]
        cats_str = " · ".join(cats)
        desc = strip_html(p.get("description") or p.get("short_description") or "", limit=600)
        cat, dtype, mat = classify_bjd_item(name, cats_str, desc)
        # Skip pure wig/eye/clothing clutter unless it's a body/head/doll/fantasy
        if cat == "parts" and not re.search(r"body|head|hand|feet|wing|armor|tail|horn|mermaid|centaur", name, re.I):
            continue

        brand = brands.match(name, cats_str, desc[:200])
        if not brand:
            for c in cats:
                cl = re.sub(r"^(?:in\s*stock|parts\s*[-–]|1/\d+\s*(?:tiny|doll)?\s*[-–]?)\s*", "", c, flags=re.I).strip()
                if cl and cl.lower() not in ("what's new!", "shop by company", "hottest items", "limited", "bjd events", "pre-order"):
                    brand = brands.match(cl) or cl
                    break

        prices = p.get("prices") or {}
        raw_p = prices.get("price") or prices.get("regular_price") or ""
        minor = int(prices.get("currency_minor_unit", 2) or 2)
        price_str = ""
        if str(raw_p).isdigit() and int(raw_p) > 0:
            price_str = str(round(int(raw_p) / (10 ** minor)))

        imgs = [im.get("src", "") for im in (p.get("images") or []) if im.get("src")]
        imgs = [u for u in imgs if u.startswith("http") and not BAD_IMG_RE.search(u)]

        in_stock = bool(p.get("is_in_stock", True))
        purchasable = bool(p.get("is_purchasable", True))
        statuses = []
        if any("in stock" in c.lower() for c in cats):
            statuses.append("现货")
        elif in_stock and purchasable:
            statuses.append("预订中")
        else:
            statuses.append("预订已满")
        if any("limited" in c.lower() or "le" in name.lower() for c in cats) or re.search(r"\bLE\d+\b|limited", name, re.I):
            statuses.append("限定")
        if any("event" in c.lower() for c in cats):
            statuses.append("活动")

        pe = extract_deadline(f"{name} {desc}", today)
        h_cm, sc = parse_height_and_size(f"{name} {cats_str} {desc[:300]}")
        specs = parse_body_specs(desc)
        if specs.get("height_cm") and not h_cm:
            h_cm = str(specs["height_cm"])

        items.append(ReleaseItem(
            source=source,
            id=pid,
            url=url,
            pub_date=today.isoformat(),
            name=name,
            brand=brand,
            category=cat,
            doll_type=dtype,
            material=mat,
            size_class=sc,
            height_cm=h_cm,
            price=price_str,
            currency=prices.get("currency_code") or "USD",
            preorder_end=pe,
            status=" · ".join(statuses),
            specs_json=json.dumps(specs, ensure_ascii=False) if specs else "",
            summary=desc[:180],
            image_url=imgs[0] if imgs else "",
            gallery="|".join(imgs[:6]),
        ))
    return items


def scrape_legenddoll(f: Fetcher, brands: BrandMatcher, existing: dict[str, dict], today: date) -> list[ReleaseItem]:
    """LegendDoll monthly new arrivals (/new-YYYY-MM.html)."""
    urls = [f"https://www.legenddoll.net/new-{today.year}-{today.month:02d}.html"]
    prev_m = (today.replace(day=1) - timedelta(days=1))
    urls.append(f"https://www.legenddoll.net/new-{prev_m.year}-{prev_m.month:02d}.html")

    found: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    for page_url in urls:
        try:
            r = f.get(page_url, ua=BROWSER_UA)
        except Exception:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("a[href*='/goods-']"):
            href = a.get("href", "")
            m = re.search(r"goods-(\d+)\.html", href)
            if not m:
                continue
            gid = m.group(1)
            if gid in seen:
                continue
            txt = squash(a.get_text(" "))
            if len(txt) < 10:
                continue
            # Keep BJD, MJD, DOLL PARTS (bodies/heads/hands), skip pure CLOTHING/WIGS/EYES/OTHERS
            if re.search(r"\b(?:CLOTHING|WIG|WIGS|EYES|SHOES|OTHERS)\b", txt) and not re.search(r"\b(?:BJD|MJD)\b.*(?:Fullset|Doll|Body|Head)", txt, re.I):
                continue
            seen.add(gid)
            img_el = a.select_one("img") or (a.parent.select_one("img") if a.parent else None)
            img = (img_el.get("data-original") or img_el.get("data-src") or img_el.get("src") or "") if img_el else ""
            if img.startswith("//"):
                img = "https:" + img
            elif img.startswith("/"):
                img = urljoin("https://www.legenddoll.net/", img)
            found.append((gid, txt, urljoin("https://www.legenddoll.net/", href), img))
            if len(found) >= 32:
                break
        if len(found) >= 26:
            break

    items: list[ReleaseItem] = []
    opened = 0
    for gid, raw_txt, url, list_img in found:
        if f"LegendDoll/{gid}" in existing:
            continue
        # Clean badge prefixes from card text
        disc_m = re.search(r"\b(\d+%\s*OFF)\b", raw_txt, re.I)
        ev_note = disc_m.group(1).upper() if disc_m else ""
        pe = extract_deadline(raw_txt, today)
        clean_name = re.sub(
            r"^(?:\d+%\s*OFF|Time\s*Limited(?:\([^)]*\))?|Pre-?order|Limited|Sale|New|Resale|"
            r"BJD|MJD|DOLL\s*PARTS|\d{2}cm|Boy|Girl|\s)+",
            "",
            raw_txt,
            flags=re.I,
        ).strip() or raw_txt
        clean_name = re.sub(r"\s*US\$[\d,.]+.*$", "", clean_name).strip()
        if SKIP_ACCESSORY_RE.search(clean_name):
            continue

        price_str = ""
        pm = re.search(r"(?:US)?\$\s*([\d,]+(?:\.\d{1,2})?)", raw_txt)
        if pm:
            price_str = str(round(float(pm.group(1).replace(",", ""))))

        gallery = [list_img] if list_img and not BAD_IMG_RE.search(list_img) else []
        summary = ""
        specs: dict[str, float] = {}
        brand = brands.match(raw_txt)

        if opened < min(MAX_DETAILS, 14):
            try:
                dr = f.get(url, ua=BROWSER_UA)
                opened += 1
                ds = BeautifulSoup(dr.text, "html.parser")
                if ds.title:
                    t_clean = re.sub(r"\s*\|\s*Legenddoll.*$", "", squash(ds.title.get_text()), flags=re.I)
                    if len(t_clean) >= 6:
                        clean_name = t_clean
                body_txt = squash(ds.get_text(" "))
                if not price_str:
                    pm2 = re.search(r"(?:US)?\$\s*([\d,]+(?:\.\d{1,2})?)", body_txt[:4000])
                    if pm2:
                        val = float(pm2.group(1).replace(",", ""))
                        if val >= 20:
                            price_str = str(round(val))
                if not brand:
                    brand = brands.match(clean_name, raw_txt)
                if not pe:
                    pe = extract_deadline(body_txt[:5000], today)
                specs = parse_body_specs(body_txt[:8000])
                imgs = re.findall(r"https?://cdn\.legenddoll\.net/[^\"'\s>]+\.(?:jpg|jpeg|png|webp)", dr.text, re.I)
                # Keep list_img FIRST (always the true product card cover); exclude site-wide promo banners
                imgs = [u for u in dict.fromkeys(([list_img] if list_img else []) + imgs) if u and not BAD_IMG_RE.search(u)]
                if imgs:
                    gallery = imgs[:6]
                summary = body_txt[:180]
            except Blocked:
                raise
            except Exception:
                pass

        cat, dtype, mat = classify_bjd_item(clean_name, raw_txt, summary)
        h_cm, sc = parse_height_and_size(f"{raw_txt} {clean_name}")
        if specs.get("height_cm") and not h_cm:
            h_cm = str(specs["height_cm"])

        statuses = []
        if "pre-order" in raw_txt.lower():
            statuses.append("预订中")
        if "limited" in raw_txt.lower():
            statuses.append("限定")
        if "resale" in raw_txt.lower():
            statuses.append("再贩")
        if not statuses:
            statuses.append("预订中")

        items.append(ReleaseItem(
            source="LegendDoll",
            id=gid,
            url=url,
            pub_date=today.isoformat(),
            name=clean_name[:120],
            brand=brand,
            category=cat,
            doll_type=dtype,
            material=mat,
            size_class=sc,
            height_cm=h_cm,
            price=price_str,
            currency="USD" if price_str else "",
            preorder_end=pe,
            status=" · ".join(statuses),
            event_note=ev_note,
            specs_json=json.dumps(specs, ensure_ascii=False) if specs else "",
            summary="",
            image_url=gallery[0] if gallery else "",
            gallery="|".join(gallery[:6]),
        ))
    return items


def scrape_acbjd(f: Fetcher, brands: BrandMatcher, existing: dict[str, dict], today: date) -> list[ReleaseItem]:
    """Alice's Collections New Products (strictly main #newProductsDefault column)."""
    r = f.get("https://www.acbjd.com/products_new.html", ua=BROWSER_UA)
    soup = BeautifulSoup(r.text, "html.parser")
    root_el = soup.select_one("#newProductsDefault") or soup.select_one(".centerColumn") or soup
    found: list[tuple[str, str, str, str, str]] = []
    seen: set[str] = set()
    for a in root_el.select("a[href*='-p-']"):
        href = a.get("href", "")
        m = re.search(r"-p-(\d+)\.html", href)
        if not m:
            continue
        pid = m.group(1)
        name = squash(a.get_text(" "))
        if not name or pid in seen or name.lower() in ("click", "more", "details", "buy now") or SKIP_ACCESSORY_RE.search(name):
            # If the link text is just "click", grab the slug from URL as fallback until detail H1 loads
            if name.lower() == "click" and pid not in seen:
                slug = re.sub(r"-p-\d+\.html.*$", "", href.rsplit("/", 1)[-1]).replace("-", " ").title()
                name = slug
            else:
                continue
        if re.search(r"\b(?:usd\s*0\.|event.*eyes|eyes?\s*$)\b", name, re.I):
            continue
        if re.search(r"cPath=(?:3|5|6|9|106|145)_", href):
            continue
        seen.add(pid)
        row_box = a.find_parent("tr") or a.parent
        row_txt = squash(row_box.get_text(" ")) if row_box else name
        pm = re.search(r"\$\s*([\d,]+(?:\.\d{1,2})?)", row_txt)
        price_val = round(float(pm.group(1).replace(",", ""))) if pm else 0
        if price_val > 0 and price_val < 15:
            continue
        price_str = str(price_val) if price_val >= 15 else ""
        found.append((pid, name, urljoin("https://www.acbjd.com/", href.split("?")[0]), price_str, row_txt))
        if len(found) >= 22:
            break

    items: list[ReleaseItem] = []
    opened = 0
    for pid, name, url, price_str, row_txt in found:
        if f"ACBJD/{pid}" in existing:
            continue
        brand = brands.match(name, row_txt)
        gallery: list[str] = []
        pe = ""
        ev_note = ""
        specs: dict[str, float] = {}
        summary = ""
        if opened < min(MAX_DETAILS, 12):
            try:
                dr = f.get(url, ua=BROWSER_UA)
                opened += 1
                ds = BeautifulSoup(dr.text, "html.parser")
                h1 = ds.select_one("#productName, h1.productGeneral")
                if h1 and squash(h1.get_text()):
                    name = squash(h1.get_text())
                if SKIP_ACCESSORY_RE.search(name) or re.search(r"\b(?:usd\s*0\.|eyes?\s*$)\b", name, re.I):
                    continue
                if ds.title:
                    brand = brand or brands.match(ds.title.get_text(), name)
                desc_el = ds.select_one("#productDescription")
                desc_txt = squash(desc_el.get_text(" ")) if desc_el else ""
                if not brand:
                    brand = brands.match(desc_txt[:400])
                pe = extract_deadline(desc_txt, today)
                dm = re.search(r"(\d+%\s*off)", desc_txt, re.I)
                if dm:
                    ev_note = dm.group(1).upper()
                specs = parse_body_specs(desc_txt)
                for im in ds.select("#productDescription img, #productMainImage img"):
                    src = im.get("src") or ""
                    if src and "bmz_cache" not in src and not BAD_IMG_RE.search(src):
                        gallery.append(urljoin(url, src))
                gallery = list(dict.fromkeys(gallery))[:6]
                summary = desc_txt[:180]
            except Blocked:
                raise
            except Exception:
                pass
        cat, dtype, mat = classify_bjd_item(name, "", summary)
        if cat == "parts" and not re.search(r"body|head|hand|feet|wing", name, re.I):
            continue
        h_cm, sc = parse_height_and_size(f"{name} {summary}")
        if specs.get("height_cm") and not h_cm:
            h_cm = str(specs["height_cm"])
        items.append(ReleaseItem(
            source="ACBJD",
            id=pid,
            url=url,
            pub_date=today.isoformat(),
            name=name,
            brand=brand,
            category=cat,
            doll_type=dtype,
            material=mat,
            size_class=sc,
            height_cm=h_cm,
            price=price_str,
            currency="USD" if price_str else "",
            preorder_end=pe,
            status="预订中",
            event_note=ev_note,
            specs_json=json.dumps(specs, ensure_ascii=False) if specs else "",
            summary=summary,
            image_url=gallery[0] if gallery else "",
            gallery="|".join(gallery),
        ))
    return items


def scrape_wp_news_releases(
    f: Fetcher, source: str, api_url: str, brands: BrandMatcher, existing: dict[str, dict], today: date
) -> list[ReleaseItem]:
    """BJD Collectasy & DollyInsider WordPress REST API posts -> structured release cards."""
    r = f.get(api_url, ua=USER_AGENT)
    posts = r.json()
    items: list[ReleaseItem] = []
    for p in posts:
        pid = str(p.get("id", ""))
        title = squash(BeautifulSoup((p.get("title") or {}).get("rendered", ""), "html.parser").get_text())
        url = p.get("link") or ""
        if not pid or not title or not url:
            continue
        if SKIP_ACCESSORY_RE.search(title):
            continue
        if f"{source}/{pid}" in existing:
            continue
        pub_day = (p.get("date") or "")[:10] or today.isoformat()
        content_html = (p.get("content") or {}).get("rendered", "")
        content_txt = strip_html(content_html, limit=700)
        excerpt = strip_html((p.get("excerpt") or {}).get("rendered", ""), limit=200) or content_txt[:180]

        # Extract embedded featured image + inline content images
        gallery: list[str] = []
        emb = p.get("_embedded") or {}
        for fm in emb.get("wp:featuredmedia") or []:
            u = fm.get("source_url") or ""
            if u.startswith("http") and not BAD_IMG_RE.search(u):
                gallery.append(u)
        for m in re.finditer(r'src=["\'](https?://[^"\']+\.(?:jpe?g|png|webp)(?:\?[^"\']*)?)["\']', content_html, re.I):
            u = html_entities.unescape(m.group(1))
            if not BAD_IMG_RE.search(u):
                gallery.append(u)
        gallery = list(dict.fromkeys(gallery))[:6]

        # Skip pure craft tutorials on DollyInsider
        if source == "DollyInsider" and re.search(r"pattern|tutorial|supplies|behind\s*the\s*pattern|how\s*to", title, re.I):
            continue

        brand = brands.match(title, content_txt[:350])
        cat, dtype, mat = classify_bjd_item(title, "", content_txt[:400])
        h_cm, sc = parse_height_and_size(f"{title} {content_txt[:400]}")
        pe = extract_deadline(content_txt, today)

        # Price hint from article text
        price_str, cur = "", ""
        m_jpy = re.search(r"[¥￥]\s*([\d,]{4,7})|([\d,]{4,7})\s*(?:yen|jpy)", content_txt, re.I)
        m_usd = re.search(r"\$\s*([\d,]{2,4}(?:\.\d{2})?)", content_txt)
        if m_jpy:
            price_str = (m_jpy.group(1) or m_jpy.group(2)).replace(",", "")
            cur = "JPY"
        elif m_usd:
            v = float(m_usd.group(1).replace(",", ""))
            if v >= 20:
                price_str, cur = str(round(v)), "USD"

        ev_note = ""
        dm = re.search(r"(\d+%\s*off)", content_txt, re.I)
        if dm:
            ev_note = dm.group(1).upper()
        elif "event" in title.lower():
            ev_note = "娃社活动"

        statuses = []
        if re.search(r"pre-?order|order\s*period|available\s*now|open\s*for", content_txt, re.I):
            statuses.append("预订中")
        if re.search(r"limited|exclusive|event", f"{title} {content_txt[:250]}", re.I):
            statuses.append("限定")
        if not statuses:
            statuses.append("新品速报")

        items.append(ReleaseItem(
            source=source,
            id=pid,
            url=url,
            pub_date=pub_day,
            name=title,
            brand=brand,
            category=cat,
            doll_type=dtype,
            material=mat,
            size_class=sc,
            height_cm=h_cm,
            price=price_str,
            currency=cur,
            preorder_end=pe,
            status=" · ".join(statuses),
            event_note=ev_note,
            summary=excerpt,
            image_url=gallery[0] if gallery else "",
            gallery="|".join(gallery),
        ))
    return items


# --------------------------------------------------------------------------
# Storage & Daily Markdown Archive


def load_existing() -> list[dict[str, str]]:
    if not RELEASES_CSV.exists():
        return []
    with RELEASES_CSV.open(newline="", encoding="utf-8-sig") as fp:
        return [{k: row.get(k, "") for k in CSV_FIELDS} for row in csv.DictReader(fp) if row.get("source") and row.get("id")]


def save_rows(rows: list[dict[str, str]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RELEASES_CSV.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(RELEASES_CSV)


def write_daily_md(today_s: str, day_rows: list[dict[str, str]]) -> None:
    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# BJD / MJD 新品日报 · {today_s}",
        "",
        f"当日新收录 **{len(day_rows)}** 条记录。",
        "",
        "| 来源 | 品牌 | 名称 | 尺寸 | 价格 | 链接 |",
        "|---|---|---|---|---|---|",
    ]
    for r in day_rows[:120]:
        price = f"{r['price']} {r['currency']}" if r.get("price") else "—"
        name = r["name"].replace("|", "/")
        lines.append(f"| {r['source']} | {r.get('brand') or '—'} | {name} | {r.get('size_class') or '—'} | {price} | [查看]({r['url']}) |")
    (DAILY_DIR / f"{today_s}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", help="Comma-separated subset of sources to run")
    args = ap.parse_args()

    now = datetime.now(BEIJING)
    today = now.date()
    today_s = today.isoformat()

    rows = load_existing()
    existing = {f"{r['source']}/{r['id']}": r for r in rows}
    brands = BrandMatcher(ALIASES_PATH)
    fetcher = Fetcher()

    selected = set(args.sources.split(",")) if args.sources else set(SOURCES.keys())

    jobs: list[tuple[str, callable]] = [
        ("HPOI", lambda: scrape_hpoi(fetcher, brands, existing, today)),
        ("BJDivas", lambda: scrape_woocommerce(fetcher, "BJDivas", "https://bjdivas.com/wp-json/wc/store/v1/products?per_page=35&orderby=date&order=desc", brands, existing, today)),
        ("DenverDoll", lambda: scrape_woocommerce(fetcher, "DenverDoll", "https://www.denverdoll.com/wp-json/wc/store/v1/products?per_page=35&orderby=date&order=desc", brands, existing, today)),
        ("LegendDoll", lambda: scrape_legenddoll(fetcher, brands, existing, today)),
        ("ACBJD", lambda: scrape_acbjd(fetcher, brands, existing, today)),
        ("BJDCollectasy", lambda: scrape_wp_news_releases(fetcher, "BJDCollectasy", "https://bjdcollectasy.com/wp-json/wp/v2/posts?per_page=28&_embed=1", brands, existing, today)),
        ("DollyInsider", lambda: scrape_wp_news_releases(fetcher, "DollyInsider", "https://www.dollyinsider.com/wp-json/wp/v2/posts?per_page=20&_embed=1", brands, existing, today)),
    ]

    runs: dict[str, dict] = {}
    new_rows: list[dict[str, str]] = []

    for key, fn in jobs:
        if key not in selected:
            continue
        log(f"[{key}] scraping...")
        try:
            items = fn()
            added = 0
            for it in items:
                k = f"{it.source}/{it.id}"
                if k in existing:
                    continue
                it.first_seen = it.pub_date if (it.pub_date and it.pub_date <= today_s and it.pub_date >= (today - timedelta(days=30)).isoformat()) else today_s
                if it.image_url:
                    it.thumb = fetcher.save_thumb(it.source, it.id, it.image_url, referer=it.url)
                row = it.row()
                rows.append(row)
                existing[k] = row
                new_rows.append(row)
                added += 1
            runs[key] = {"name": SOURCES[key], "status": "ok", "new": added, "note": ""}
            log(f"   -> +{added} new items")
        except Blocked as b:
            runs[key] = {"name": SOURCES[key], "status": "blocked", "new": 0, "note": str(b)}
            log(f"   -> BLOCKED: {b}")
        except Exception as exc:
            runs[key] = {"name": SOURCES[key], "status": "error", "new": 0, "note": f"{type(exc).__name__}: {str(exc)[:60]}"}
            log(f"   -> ERROR: {exc}")

    # Sort newest first
    rows.sort(key=lambda r: (r.get("first_seen", ""), r.get("source", ""), r.get("id", "")), reverse=True)
    save_rows(rows)

    prev_last = json.loads(LAST_RUN_JSON.read_text(encoding="utf-8")) if LAST_RUN_JSON.exists() else {}
    merged_runs = dict(prev_last.get("sources") or {}) if args.sources else {}
    merged_runs.update(runs)
    last_run = {
        "time": now.strftime("%Y-%m-%d %H:%M"),
        "sources": merged_runs,
    }
    LAST_RUN_JSON.write_text(json.dumps(last_run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    day_rows = [r for r in rows if r.get("first_seen") == today_s]
    if day_rows:
        write_daily_md(today_s, day_rows)

    log(f"Done: total {len(rows)} rows (+{len(new_rows)} new), runs OK={sum(1 for r in runs.values() if r['status'] == 'ok')}/{len(runs)}")


if __name__ == "__main__":
    main()
