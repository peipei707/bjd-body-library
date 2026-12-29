#!/usr/bin/env python3
"""Build the revamped BJD Archive & Body Atlas site (index.html + version.json + thumbs/).

Reads:
  data/releases.csv   daily multi-source BJD/MJD new releases
  data/bodies.json    140+ enriched BJD/MJD body reference entries
  data/brands.json    68+ global BJD/MJD brand profiles & compatibility graph
  data/forums.json    global BJD forum & community deep-dive intelligence
  data/events.json    active company events, preorder deadlines, new bodies & PSAs
  data/brief.json     daily/weekly intelligence radar brief
  data/last_run.json  scraper health log

Writes directly to repo root (for instant GitHub Pages `main /` & local file viewing):
  index.html
  version.json
  icon.svg, manifest.webmanifest
  thumbs/bodies/<id>/... (optimized WebP thumbnails generated from images/)
"""

from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import shutil
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PAGE = ROOT / "page"
THUMBS_BODIES = ROOT / "thumbs" / "bodies"

BEIJING = timezone(timedelta(hours=8))
TILE = 3 / 4
USD_TO_CNY = 7.15
JPY_TO_CNY = 0.047
EUR_TO_CNY = 7.80
DAYS = 30

CATEGORIES = {
    "fullset": "整娃 · 全套",
    "body": "单售素体",
    "head": "单头 · 官妆",
    "mjd": "软胶 · MJD · 盲盒",
    "fantasy": "人外 · 幻想体",
    "parts": "配件 · 官服",
}

SIZE_ORDER = ["叔叔体", "三分", "大四分", "四分", "六分", "八分", "十二分", "其他"]

SOURCE_PRIORITY = ["HPOI", "BJDivas", "DenverDoll", "LegendDoll", "ACBJD", "BJDCollectasy", "DollyInsider"]


def squash(text: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def bare(text: str) -> str:
    s = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(ch for ch in s if ch.isalnum())


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def to_cny(price: int | None, cur: str) -> int | None:
    if price is None:
        return None
    if cur == "CNY":
        return price
    if cur == "USD":
        return round(price * USD_TO_CNY)
    if cur == "JPY":
        return round(price * JPY_TO_CNY)
    if cur == "EUR":
        return round(price * EUR_TO_CNY)
    return None


def frame_of(path: Path) -> dict:
    """Detect aspect ratio & edge background color for seamless 3:4 portrait framing."""
    def tone(rgb, box) -> str:
        return "#%02x%02x%02x" % rgb.crop(box).resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))

    try:
        with Image.open(path) as im:
            w, h = im.size
            if w <= 0 or h <= 0:
                return {}
            shape = (w / h) / TILE
            if 0.88 <= shape <= 1.14:
                return {}
            rgb = im.convert("RGB")
            corners = [rgb.getpixel(xy) for xy in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2))]
            if max(max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3)) <= 26:
                return {"fit": 1, "bg": "#%02x%02x%02x" % tuple(round(sum(c[i] for c in corners) / 4) for i in range(3))}
            edge = max(2, round(min(w, h) * 0.04))
            if shape > 1:
                return {"fit": 1, "bg": [tone(rgb, (0, 0, w, edge)), tone(rgb, (0, h - edge, w, h)), "v"]}
            return {"fit": 1, "bg": [tone(rgb, (0, 0, edge, h)), tone(rgb, (w - edge, 0, w, h)), "h"]}
    except Exception:
        return {}


def file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()[:8]


def ensure_body_thumb(body_id: str, rel_img: str, idx: int) -> tuple[str, Path | None]:
    """Convert images/<id>/... to fast WebP under thumbs/bodies/<id>/ and return hashed rel path."""
    src = ROOT / rel_img
    if not src.is_file():
        return "", None
    dest = THUMBS_BODIES / body_id / f"{idx:02d}.webp"
    if not dest.is_file() or dest.stat().st_mtime < src.stat().st_mtime:
        try:
            with Image.open(src) as im:
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGB")
                im.thumbnail((520, 720), Image.Resampling.LANCZOS)
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".tmp")
                im.save(tmp, format="WEBP", quality=82, method=4)
                tmp.replace(dest)
        except Exception:
            return rel_img, src
    rel = f"thumbs/bodies/{body_id}/{idx:02d}.webp"
    return f"{rel}?v={file_hash(dest)}", dest


def load_releases(today: date) -> tuple[list[dict], list[dict], Counter]:
    csv_path = DATA / "releases.csv"
    if not csv_path.exists():
        return [], [], Counter()

    rows: list[dict[str, str]] = []
    with csv_path.open(newline="", encoding="utf-8-sig") as fp:
        for row in csv.DictReader(fp):
            if row.get("source") and row.get("id") and row.get("name"):
                clean = {k: (v or "").strip() for k, v in row.items()}
                clean["name"] = re.sub(r"^(?:中文名称|名称)[：:]\s*", "", clean["name"])
                clean["name"] = re.sub(r"^(?:CLOTHING|SHOES|WIG|WIGS)\s+(?:\d{2}cm\s+)?(?:Boy\s+|Girl\s+)*", "", clean["name"]).strip()
                clean["name"] = re.sub(r"\s*\$\s*[\d.,]+.*$", "", clean["name"]).strip()
                if re.search(r"\b(?:hands?\s*(?:&|and)?\s*feet|lower\s*body\s*parts|upper\s*body\s*parts|body\s*parts|bjd\s*clothes|bjd\s*shoes|outfit\s*set|clothes|clothing|shoes|boots|shirt|hair\s*parts|halloween\s*eyes|pauldron|cuisse)\b|官服|娃衣|套装服", clean["name"], re.I) and not re.search(r"fullset|full\s*set|盲盒", clean["name"], re.I):
                    clean["category"] = "parts"
                rows.append(clean)

    # Cross-source merge when exact (brand, normalized short name) match across different sources
    groups: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        b = bare(r.get("brand", ""))
        n = bare(re.sub(r"\b(?:fullset|full\s*set|limited|pre-?order|bjd|mjd|doll|ver\.?\s*\d)\b", "", r["name"], flags=re.I))
        key = f"{b}:{n[:18]}" if (b and len(n) >= 5) else f"{r['source']}/{r['id']}"
        grp = groups.setdefault(key, [])
        if any(g["source"] == r["source"] for g in grp):
            groups[f"{r['source']}/{r['id']}"] = [r]
        else:
            grp.append(r)

    products: list[dict] = []
    for members in groups.values():
        members.sort(key=lambda m: SOURCE_PRIORITY.index(m["source"]) if m["source"] in SOURCE_PRIORITY else 99)
        primary = members[0]
        offers = []
        flags = set()
        for m in members:
            p_int = int(m["price"]) if m.get("price", "").isdigit() else None
            cur = m.get("currency") or ""
            cny = to_cny(p_int, cur)
            st_list = [s.strip() for s in (m.get("status") or "").split("·") if s.strip()]
            off = {"s": m["source"], "id": m["id"], "url": m["url"]}
            if p_int is not None:
                off["price"] = p_int
                off["cur"] = cur
                if cny is not None and cur != "CNY":
                    off["cny"] = cny
            if st_list:
                off["st"] = st_list
            if m.get("event_note"):
                off["ev"] = m["event_note"]
            if m.get("preorder_end"):
                off["pe"] = m["preorder_end"]
            offers.append(off)
            if "预订中" in st_list:
                flags.add("pre")
            if "现货" in st_list:
                flags.add("stock")
            if "限定" in st_list:
                flags.add("ltd")
            if "再贩" in st_list:
                flags.add("re")
            if "预订已满" in st_list:
                flags.add("sold")
            if m.get("event_note"):
                flags.add("event")

        if len(offers) >= 2:
            flags.add("multi")

        priced = next((o for o in offers if "price" in o), None)
        pe = min((o["pe"] for o in offers if o.get("pe")), default="")
        thumb_src = ""
        thumb_file: Path | None = None
        for m in members:
            t = m.get("thumb", "")
            if t and (ROOT / t).is_file():
                thumb_file = ROOT / t
                thumb_src = f"{t}?v={file_hash(thumb_file)}"
                break
        gal: list[str] = []
        for m in members:
            for u in (m.get("gallery") or "").split("|"):
                if u.startswith("http") and u not in gal:
                    gal.append(u)
            if not m.get("gallery") and (m.get("image_url") or "").startswith("http") and m["image_url"] not in gal:
                gal.append(m["image_url"])

        specs = {}
        for m in members:
            if m.get("specs_json"):
                try:
                    specs.update(json.loads(m["specs_json"]))
                except Exception:
                    pass

        item: dict = {
            "k": f"{primary['source']}/{primary['id']}",
            "keys": [f"{m['source']}/{m['id']}" for m in members],
            "day": min(m.get("first_seen") or today.isoformat() for m in members),
            "name": primary["name"],
            "brand": next((m["brand"] for m in members if m.get("brand")), ""),
            "cat": primary.get("category") or "fullset",
            "dtype": primary.get("doll_type") or "BJD",
            "mat": primary.get("material") or "树脂",
            "sc": next((m["size_class"] for m in members if m.get("size_class")), ""),
            "h": next((float(m["height_cm"]) for m in members if m.get("height_cm")), None),
            "offers": offers,
            "flags": sorted(flags),
        }
        if primary.get("name_alt"):
            item["alt"] = primary["name_alt"]
        if priced:
            item["price"] = priced["price"]
            item["cur"] = priced["cur"]
            if priced.get("cny") is not None:
                item["cny"] = priced["cny"]
        if pe:
            item["pe"] = pe
        rel = next((m["release"] for m in members if m.get("release")), "")
        if rel:
            item["rel"] = rel
        ev_note = next((m["event_note"] for m in members if m.get("event_note")), "")
        if ev_note:
            item["ev"] = ev_note
        summary = next((m["summary"] for m in members if m.get("summary")), "")
        if summary:
            item["sum"] = summary
        if specs:
            item["specs"] = specs
        if thumb_src and thumb_file:
            item["img"] = thumb_src
            item |= frame_of(thumb_file)
        if gal:
            item["gal"] = gal[:6]
        # HPOI popularity if present
        hpoi = next((m for m in members if m["source"] == "HPOI"), None)
        if hpoi and any(hpoi.get(k, "").isdigit() and int(hpoi[k]) > 0 for k in ("follows", "wants", "preorders", "owned")):
            item["hot"] = {
                "f": int(hpoi.get("follows") or 0),
                "w": int(hpoi.get("wants") or 0),
                "p": int(hpoi.get("preorders") or 0),
                "o": int(hpoi.get("owned") or 0),
                "at": hpoi.get("stats_date") or "",
            }
        products.append(item)

    days = sorted({p["day"] for p in products if p.get("day")}, reverse=True)[:DAYS]
    day_set = set(days)
    recent_items = [p for p in products if p["day"] in day_set or p.get("pe", "") >= today.isoformat()]
    recent_items.sort(key=lambda p: (p["day"], 1 if p["cat"] == "body" else 0, len(p["offers"]), p["k"]), reverse=True)
    days_meta = [{"day": d, "count": sum(1 for p in recent_items if p["day"] == d)} for d in days]
    day_added = Counter(r["source"] for r in rows if r.get("first_seen") == (days[0] if days else today.isoformat()))
    return recent_items, days_meta, day_added


def build_bodies() -> list[dict]:
    raw_bodies = load_json(DATA / "bodies.json", [])
    out: list[dict] = []
    for b in raw_bodies:
        bid = b["id"]
        views_out = []
        primary_thumb = ""
        primary_frame = {}
        for idx, v in enumerate(b.get("views") or [], 1):
            u = (v or {}).get("url") or ""
            if u.startswith("images/"):
                th, th_path = ensure_body_thumb(bid, u, idx)
                if th:
                    views_out.append({
                        "view": v.get("view", "正面"),
                        "part": v.get("part", "全身"),
                        "thumb": th,
                        "orig": u,
                    })
                    if not primary_thumb and th_path:
                        primary_thumb = th
                        primary_frame = frame_of(th_path)
            elif u.startswith("https://"):
                views_out.append({
                    "view": v.get("view", "正面"),
                    "part": v.get("part", "全身"),
                    "thumb": u,
                    "orig": u,
                })
                if not primary_thumb:
                    primary_thumb = u

        item = {
            "id": bid,
            "brand": b["brand"],
            "brand_cn": b.get("brand_cn") or b["brand"],
            "country": b.get("country", ""),
            "name": b["name"],
            "name_cn": b.get("name_cn") or b["name"],
            "type": b.get("type", "BJD"),
            "mat": b.get("material", "树脂"),
            "scale": b.get("scale", ""),
            "sc": b.get("size_class", "其他"),
            "h": b.get("height_cm"),
            "gender": b.get("gender", "neutral"),
            "styles": b.get("styles") or [],
            "bust": b.get("bust_options") or [],
            "specs": b.get("specs") or {},
            "price_cny": b.get("price_cny"),
            "price_usd": b.get("price_usd"),
            "avail": b.get("availability", ""),
            "hybrid": b.get("hybrid_notes", ""),
            "notes": b.get("notes", ""),
            "source": b.get("source") or {},
            "views": views_out,
        }
        if primary_thumb:
            item["img"] = primary_thumb
            item |= primary_frame
        out.append(item)
    return out


def hash_thumb_if_exists(rel: str) -> str:
    if not rel or not rel.startswith("thumbs/"):
        return rel
    clean = rel.split("?")[0]
    p = ROOT / clean
    if not p.is_file():
        return ""
    return f"{clean}?v={file_hash(p)}"


def main() -> None:
    today = datetime.now(BEIJING).date()
    last_run = load_json(DATA / "last_run.json", {})
    brands = load_json(DATA / "brands.json", {})
    forums = load_json(DATA / "forums.json", {"items": [], "runs": {}, "cats": {}})
    events = load_json(DATA / "events.json", {"items": [], "types": {}})
    brief = load_json(DATA / "brief.json", None)

    releases, days_meta, day_added = load_releases(today)
    bodies = build_bodies()

    # Hash forum & event local thumbnails
    for fi in forums.get("items") or []:
        if fi.get("thumb"):
            fi["thumb"] = hash_thumb_if_exists(fi["thumb"])
    for ev in events.get("items") or []:
        if ev.get("img"):
            ev["img"] = hash_thumb_if_exists(ev["img"])
    if brief:
        for fp in brief.get("forum_picks") or []:
            if fp.get("thumb"):
                fp["thumb"] = hash_thumb_if_exists(fp["thumb"])
        for ev in brief.get("alerts") or []:
            if ev.get("img"):
                ev["img"] = hash_thumb_if_exists(ev["img"])

    runs = {}
    for k, v in (last_run.get("sources") or {}).items():
        runs[k] = {**v, "new": day_added.get(k, v.get("new", 0))}

    payload = {
        "updated": last_run.get("time") or datetime.now(BEIJING).strftime("%Y-%m-%d %H:%M"),
        "usd": USD_TO_CNY,
        "jpy": JPY_TO_CNY,
        "eur": EUR_TO_CNY,
        "cats": CATEGORIES,
        "sizes": SIZE_ORDER,
        "days": days_meta,
        "runs": runs,
        "releases": releases,
        "bodies": bodies,
        "brands": brands,
        "forums": forums,
        "events": events,
        "brief": brief,
    }

    # Copy static assets (icon.svg, manifest.webmanifest) to repo root
    static_dir = PAGE / "static"
    if static_dir.is_dir():
        for p in static_dir.iterdir():
            if p.is_file():
                shutil.copyfile(p, ROOT / p.name)

    tpl = (PAGE / "template.html").read_text(encoding="utf-8")
    css = (PAGE / "app.css").read_text(encoding="utf-8")
    js = (PAGE / "app.js").read_text(encoding="utf-8")
    data_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    for mark, content in (("__APP_CSS__", css), ("__APP_JS__", js), ("__BJD_DATA__", data_str)):
        if tpl.count(mark) != 1:
            raise SystemExit(f"template.html missing {mark}")
        if mark != "__BJD_DATA__" and re.search(r"</(script|style)", content, re.I):
            raise SystemExit(f"{mark} contains forbidden closing tag")
        tpl = tpl.replace(mark, content)

    (ROOT / "index.html").write_text(tpl, encoding="utf-8")
    (ROOT / "version.json").write_text(json.dumps({"updated": payload["updated"]}) + "\n", encoding="utf-8")

    b_imgs = sum(1 for b in bodies if b.get("img"))
    r_imgs = sum(1 for r in releases if r.get("img"))
    print(
        f"Built index.html ({(ROOT / 'index.html').stat().st_size / 1024:.0f} KB): "
        f"{len(releases)} releases ({r_imgs} w/img), {len(bodies)} bodies ({b_imgs} w/img), "
        f"{len(brands)} brands, {len(forums.get('items') or [])} forum posts, {len(events.get('items') or [])} events"
    )


if __name__ == "__main__":
    main()
