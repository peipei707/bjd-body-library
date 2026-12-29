#!/usr/bin/env python3
"""bjd-archive intelligence radar: global BJD forum deep-dive, company events,
snapshot change alerts, weekly intelligence brief (AI or rule fallback), and
optional Telegram Bot morning push.

Crawls verified public BJD forums, wikis, official blogs, and event boards:
  - DollDreaming (EN forum: DD News, Smart Doll News, Imomo/TinyFox/Other Dolls, Resin BJDs)
  - Matériel Céleste (FR/EU forum: Compagnies BJD, Discussion Générale BJD)
  - BJD-Club (RU/CIS forum: News & Indie Preorders, Dollscar Exhibitions)
  - Den of Angels BJD Wiki (MediaWiki API recent updates)
  - Volks Dollfie News & Blog (JP official SD/DD announcements)
  - LegendDoll Activity & Official Notices (company events, % OFF deadlines, factory PSAs)
  - BJDivas Blog RSS & Denver Doll Emporium Blog RSS
  - BJD Collectasy & DollyInsider news highlights

Outputs under data/:
  data/forums.json          rolling 60-day global BJD forum & community intelligence
  data/events.json          active company events, preorder deadlines, new bodies & PSA alerts
  data/state_snapshot.json  previous-run product state for price/stock diffing
  data/brief.json           latest daily/weekly BJD radar brief (AI or rule engine)
  data/radar_state.json     push deduplication metadata
"""

from __future__ import annotations

import argparse
import csv
import email.utils
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RELEASES_CSV = DATA_DIR / "releases.csv"
BODIES_JSON = DATA_DIR / "bodies.json"
FORUMS_PATH = DATA_DIR / "forums.json"
EVENTS_PATH = DATA_DIR / "events.json"
SNAPSHOT_PATH = DATA_DIR / "state_snapshot.json"
BRIEF_PATH = DATA_DIR / "brief.json"
RADAR_STATE_PATH = DATA_DIR / "radar_state.json"
FORUM_THUMBS_DIR = ROOT / "thumbs" / "forums"

BEIJING = timezone(timedelta(hours=8))
USER_AGENT = "bjd-archive/1.0 (+https://github.com/peipei707/bjd-body-library)"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
DEFAULT_SITE_URL = "https://peipei707.github.io/bjd-body-library/"
DEFAULT_LLM_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_LLM_MODEL = "deepseek-chat"

FORUM_CATS: dict[str, str] = {
    "forum": "海外论坛",
    "official": "官方公告",
    "media": "情报媒体",
    "dealer": "代理快讯",
    "wiki": "百科词条",
}

EVENT_TYPES: dict[str, str] = {
    "company_event": "娃社折扣",
    "closing_soon": "临期截单",
    "new_body": "全新素体",
    "forum_psa": "社区预警",
    "limited_stock": "限量现货",
    "price_drop": "降价变动",
    "sold_out": "新转售罄",
    "restock": "恢复可订",
}

TOPIC_TAG_RULES: tuple[tuple[str, re.Pattern], ...] = (
    ("娃社预警", re.compile(
        r"fermeture|закрывается|closing|closed|проблемы|dollshe|scam|recast|подделк|tariff|"
        r"shipping\s*reg|cpsc|no\s*more\s*dhl|psa|warning|notice|blushing|停运|预警|闭社|停产",
        re.I,
    )),
    ("素体与配头", re.compile(
        r"\bbody\b|\bbodies\b|hybrid|alternate\s*bodies|neck|measurement|propor|sculpt|head\b|"
        r"голова|素体|配头|脖围|混搭|关节",
        re.I,
    )),
    ("肤色与树脂", re.compile(
        r"resin|stain|yellowing|blush|skin\s*tone|color\s*match|transparente|tan\s*skin|肤色|树脂|色差|染色",
        re.I,
    )),
    ("展会活动", re.compile(
        r"dolpa|dollscar|event|sale|\d+%\s*off|winter\s*event|christmas|new\s*year|meet\b|"
        r"exhibition|expo|撮影会|выставк|活动|折扣|展会",
        re.I,
    )),
    ("胶皮与MJD", re.compile(
        r"dollfie\s*dream|\bdd\b|\bddh\b|\bmdd\b|\bdds\b|smart\s*doll|imomo|tinyfox|obitsu|"
        r"azone|nendoroid\s*doll|harmonia|blythe|pullip|vinyl|\bmjd\b|dollymate|puyoodoll",
        re.I,
    )),
    ("新品爆料", re.compile(
        r"pre-?order|предзаказ|new\s*release|release|announced|debut|limited|full\s*set|"
        r"2\.0|ver\.?\s*[23]|开订|预售|新品|限定|新作",
        re.I,
    )),
)

# Quick bilingual pattern translator for common non-Chinese forum/PSA headlines when no LLM key is set
ZH_GLOSS_RULES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"iple\s*house.*(?:закрывается|fermeture|clos)", re.I), "【圈内热议】韩系老牌写实大社 Iplehouse 传出关停/结业动向讨论"),
    (re.compile(r"fermeture\s+de\s+den\s+of\s+angels", re.I), "【论坛大事】关于国际最大 BJD 论坛 Den of Angels (DoA) 关停与转型讨论"),
    (re.compile(r"проблемы\s+с\s+dollshe", re.I), "【工期预警】Dollshe 长期交付延迟与订单问题集中追踪帖"),
    (re.compile(r"in\s+memoriam.*compagnies\s+ferm", re.I), "【娃社档案】已关停或合并的 BJD 历史品牌名录整理（欧洲社区维护）"),
    (re.compile(r"imomodoll\s+discussion", re.I), "【超热长帖】Imomo Doll 软胶素体综合讨论（配头/娃衣/染色/新体）"),
    (re.compile(r"alternate\s+bodies", re.I), "【素体深挖】小众与替代型胶皮/树脂素体横向对比与配头讨论"),
    (re.compile(r"changes\s+to\s+body\s+blushing.*asleep", re.I), "【官宣通知】睡神 Asleep Eidolon 素体体妆服务政策调整公告"),
    (re.compile(r"dollzone.*arriving\s+in\s+batches", re.I), "【出货动态】DollZone 娃之领域分批出货进度通知"),
    (re.compile(r"u\.?s\.?\s*cpsc\s*shipping", re.I), "【物流政策】美国 CPSC 玩具进口合规与跨国邮寄规则说明"),
    (re.compile(r"no\s+more\s+dhl", re.I), "【物流预警】部分日系/海外渠道停用 DHL 国际直邮讨论"),
    (re.compile(r"trump\s+tariffs", re.I), "【税费热议】欧美关税调整对跨国 BJD 订单成本影响讨论"),
    (re.compile(r"dollfie\s+dream\s+sister\s+maomao", re.I), "【DD 新品热议】Volks DDS《药屋少女的呢喃》猫猫 发售讨论"),
    (re.compile(r"dollfie\s+dream\s+kaito\s+2\.0", re.I), "【DD 新品热议】Volks Dollfie Dream KAITO 2.0 重制版讨论"),
    (re.compile(r"dollfie\s+dream\s+megurine\s+luka.*meiko", re.I), "【DD 新品热议】Volks DD 巡音流歌 2.0 & MEIKO 2.0 发布讨论"),
    (re.compile(r"dollymate.*puyoodoll", re.I), "【MJD 新品讨论】Puyoodoll Dollymate 联名系列《学园偶像大师》秦谷美铃"),
    (re.compile(r"dollscar\s*202[67]", re.I), "【国际娃展】莫斯科大型 BJD 展会 Dollscar 参展与日程情报"),
    (re.compile(r"предзаказ.*victor.*smilesdoll", re.I), "【独立作者预售】俄系独立雕塑师 SmilesDolls 三分男头 Victor 开仓"),
    (re.compile(r"mister\s+minou.*mina", re.I), "【欧洲独立社】法国独立娃社 Mister Minou 透明特肌 Mina 预售讨论"),
    (re.compile(r"poddelk|подделк|recast", re.I), "【防雷置顶】社区正版鉴别与防 D 娃（翻模）警示指南"),
    (re.compile(r"anime\s+bjds", re.I), "【深度专题】二次元动漫风树脂 BJD 与软胶娃长青综合讨论帖"),
    (re.compile(r"resin\s+nightmares", re.I), "【避雷吐槽】树脂 BJD 养娃/收娃踩坑与翻车实录分享"),
    (re.compile(r"sp[eé]culation.*cotes\s+du\s+march", re.I), "【二级市场】BJD 二手行情估值与溢价现象深度讨论"),
)

MONTHS_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def log(msg: str) -> None:
    print(msg, flush=True)


def squash(text: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def strip_html(raw: str | None, limit: int = 180) -> str:
    if not raw:
        return ""
    t = squash(BeautifulSoup(raw, "html.parser").get_text(" "))
    return (t[: limit - 1].rstrip() + "…") if len(t) > limit else t


def short_hash(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8", errors="ignore")).hexdigest()[:12]


def read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def tag_topic(title: str, summary: str = "", default_tags: list[str] | None = None) -> list[str]:
    blob = f"{title} {summary}"
    tags = list(default_tags or [])
    for label, pat in TOPIC_TAG_RULES:
        if label not in tags and pat.search(blob):
            tags.append(label)
        if len(tags) >= 3:
            break
    if not tags:
        tags.append("新品爆料")
    return tags


def gloss_zh(title: str) -> str:
    for pat, zh in ZH_GLOSS_RULES:
        if pat.search(title):
            return zh
    return ""


def parse_event_end(text: str, ref: date) -> str:
    # e.g. "November 30 at 00:00 ~ December 31 at 15:00"
    m = re.search(r"[~～\-–to]+\s*([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(202\d))?", text, re.I)
    if m:
        mon = MONTHS_EN.get(m.group(1).lower())
        if mon:
            yr = int(m.group(3)) if m.group(3) else ref.year
            try:
                d = date(yr, mon, int(m.group(2)))
                if not m.group(3) and d < ref - timedelta(days=30):
                    d = d.replace(year=ref.year + 1)
                return d.isoformat()
            except ValueError:
                pass
    m2 = re.search(r"(?:~|-|–|to|until|至)\s*(202\d)[./-](\d{1,2})[./-](\d{1,2})", text, re.I)
    if m2:
        try:
            return date(int(m2.group(1)), int(m2.group(2)), int(m2.group(3))).isoformat()
        except ValueError:
            pass
    return ""


def day_delta(iso_day: str, today: date) -> int | None:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso_day or "")
    if not m:
        return None
    try:
        return (date(int(m.group(1)), int(m.group(2)), int(m.group(3))) - today).days
    except ValueError:
        return None


def save_forum_thumb(session: requests.Session, fid: str, img_url: str, referer: str = "") -> str:
    if not img_url or not img_url.startswith("https://"):
        return ""
    if any(b in img_url.lower() for b in ("logo", "icon", "avatar", "emoji", "banner", "spacer", ".gif", ".svg")):
        return ""
    rel = f"thumbs/forums/{fid}.webp"
    dest = ROOT / rel
    if dest.is_file() and dest.stat().st_size > 300:
        return rel
    try:
        r = session.get(img_url, headers={"Referer": referer, "User-Agent": BROWSER_UA}, timeout=12)
        if r.status_code != 200 or len(r.content) < 1000:
            return ""
        with Image.open(io.BytesIO(r.content)) as im:
            if min(im.size) < 64:
                return ""
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGB")
            im.thumbnail((360, 360), Image.Resampling.LANCZOS)
            FORUM_THUMBS_DIR.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            im.save(tmp, format="WEBP", quality=78, method=4)
            tmp.replace(dest)
        return rel
    except Exception:
        return ""


class PoliteSession:
    def __init__(self) -> None:
        self.s = requests.Session()
        self.robots: dict[str, tuple[urllib.robotparser.RobotFileParser | None, float]] = {}
        self.last: dict[str, float] = {}

    def _init_robots(self, origin: str) -> tuple[urllib.robotparser.RobotFileParser | None, float]:
        if origin not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            delay = 1.2
            try:
                r = self.s.get(f"{origin}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=8)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    cd = rp.crawl_delay(USER_AGENT) or rp.crawl_delay("*")
                    if cd:
                        delay = min(float(cd), 10.5)
                    self.robots[origin] = (rp, delay)
                else:
                    self.robots[origin] = (None, delay)
            except Exception:
                self.robots[origin] = (None, delay)
        return self.robots[origin]

    def get(self, url: str, ua: str = BROWSER_UA, check_robots: bool = True) -> requests.Response:
        p = urllib.parse.urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        rp, delay = self._init_robots(origin)
        if check_robots and rp is not None and not rp.can_fetch(USER_AGENT, url):
            raise PermissionError("robots.txt disallowed")
        wait = self.last.get(p.netloc, float("-inf")) + delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last[p.netloc] = time.monotonic()
        for i in (1, 2):
            try:
                r = self.s.get(url, headers={"User-Agent": ua, "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}, timeout=16)
                r.raise_for_status()
                return r
            except Exception:
                if i == 2:
                    raise
                time.sleep(1.5)
        raise RuntimeError("unreachable")


# --------------------------------------------------------------------------
# 1. Global BJD Forum & Community Deep-Dive Crawlers


def crawl_dolldreaming(ps: PoliteSession, today_s: str) -> tuple[list[dict], dict]:
    """DollDreaming Forum (EN — DD, Smart Doll, Imomo/TinyFox, Resin BJDs).
    Respects robots.txt Crawl-delay: 10s (capped to 3 highest-value boards per run)."""
    boards = [
        ("DD 新品与展会", "https://www.dolldreaming.com/forum/41-news-events/", ["胶皮与MJD", "新品爆料"]),
        ("Imomo / TinyFox / 其他胶皮", "https://www.dolldreaming.com/forum/73-general-discussions/", ["胶皮与MJD", "素体与配头"]),
        ("树脂 BJD 讨论区", "https://www.dolldreaming.com/forum/62-resin-bjds/", ["素体与配头"]),
    ]
    out: list[dict] = []
    ok_boards = 0
    for board_name, url, base_tags in boards:
        try:
            r = ps.get(url, ua=BROWSER_UA)
            ok_boards += 1
            soup = BeautifulSoup(r.text, "html.parser")
            for li in soup.select("li.ipsDataItem")[:10]:
                a = li.select_one("h4 a[href*='/topic/'], .ipsDataItem_title a[href*='/topic/']")
                if not a:
                    continue
                title = squash(a.get_text(" "))
                href = a.get("href") or ""
                if not title or not href.startswith("http"):
                    continue
                # Skip trivial/meet-only spam if 0 replies and old
                rep_el = li.select_one(".ipsDataItem_stats_number")
                replies = int(re.sub(r"\D", "", rep_el.get_text()) or "0") if rep_el else 0
                tm_all = li.select("time")
                # Last time element in IPS row is usually latest activity
                dt_iso = ""
                for tm in reversed(tm_all):
                    if tm.get("datetime"):
                        dt_iso = tm["datetime"][:10]
                        break
                day = dt_iso or today_s
                fid = short_hash("DollDreaming", href.split("?")[0])
                out.append({
                    "id": fid,
                    "src": "DollDreaming",
                    "src_name": "DollDreaming 论坛",
                    "board": board_name,
                    "cat": "forum",
                    "lang": "EN",
                    "title": title,
                    "zh": gloss_zh(title),
                    "summary": f"板块：{board_name} · {replies} 条回复讨论",
                    "replies": replies,
                    "url": href.split("?")[0],
                    "day": day,
                    "tags": tag_topic(title, board_name, base_tags),
                })
        except Exception as exc:
            log(f"  DollDreaming [{board_name}] err: {exc}")
    run = {"name": "DollDreaming 论坛", "cat": "forum", "status": "ok" if ok_boards else "error", "count": len(out), "note": f"{ok_boards}/{len(boards)} 板块"}
    return out, run


def crawl_materielceleste(ps: PoliteSession, today_s: str) -> tuple[list[dict], dict]:
    """Matériel Céleste (FR/EU 20-year BJD Forum)."""
    boards = [
        ("娃社动态与新品", "https://www.materielceleste.com/f25-compagnies-bjd"),
        ("综合讨论与行业大事", "https://www.materielceleste.com/f9-discussion-generale-bjd"),
    ]
    out: list[dict] = []
    ok_boards = 0
    skip_re = re.compile(r"r[eè]gles\s+forum|anniversaire|bienvenue|parrainage|besoin\s+d['’]une\s+traduction|nouveau/lle|sujets\s+de\s+compagnies|liste\s+des\s+sites", re.I)
    for board_name, url in boards:
        try:
            r = ps.get(url, ua=BROWSER_UA)
            ok_boards += 1
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.select("a.topictitle")[:18]:
                title = squash(a.get_text(" "))
                href = urllib.parse.urljoin("https://www.materielceleste.com/", a.get("href") or "")
                if not title or skip_re.search(title):
                    continue
                row = a.find_parent("tr") or a.find_parent("li") or a.parent
                replies = 0
                if row:
                    m_rep = re.search(r"\b(\d{1,5})\b\s*(?:réponses?|replies?)", row.get_text(" "), re.I)
                    if m_rep:
                        replies = int(m_rep.group(1))
                fid = short_hash("MaterielCeleste", href)
                out.append({
                    "id": fid,
                    "src": "MaterielCeleste",
                    "src_name": "Matériel Céleste 论坛",
                    "board": board_name,
                    "cat": "forum",
                    "lang": "FR",
                    "title": title,
                    "zh": gloss_zh(title),
                    "summary": f"欧洲法语 BJD 论坛 · {board_name}",
                    "replies": replies,
                    "url": href,
                    "day": today_s,
                    "tags": tag_topic(title, ""),
                })
                if len([x for x in out if x["board"] == board_name]) >= 8:
                    break
        except Exception as exc:
            log(f"  MaterielCeleste [{board_name}] err: {exc}")
    run = {"name": "Matériel Céleste (欧)", "cat": "forum", "status": "ok" if ok_boards else "error", "count": len(out), "note": f"{ok_boards}/{len(boards)} 板块"}
    return out, run


def crawl_bjdclub(ps: PoliteSession, today_s: str) -> tuple[list[dict], dict]:
    """BJD-Club (RU/CIS major BJD Forum: News/Preorders & Dollscar Exhibitions)."""
    boards = [
        ("新品预售与品牌预警", "https://bjdclub.ru/viewforum.php?f=8"),
        ("Dollscar 国际娃展", "https://bjdclub.ru/viewforum.php?f=127"),
    ]
    out: list[dict] = []
    ok_boards = 0
    skip_re = re.compile(r"правила\s+оформления|from\s+a\s+random\s+click|ищу\s+редкость|новогодний\s+боб|новый\s+email", re.I)
    for board_name, url in boards:
        try:
            r = ps.get(url, ua=BROWSER_UA)
            ok_boards += 1
            soup = BeautifulSoup(r.text, "html.parser")
            kept = 0
            for a in soup.select("a.topictitle")[:20]:
                title = squash(a.get_text(" "))
                href = urllib.parse.urljoin("https://bjdclub.ru/", a.get("href") or "")
                href = re.sub(r"&sid=[a-f0-9]+", "", href)
                if not title or skip_re.search(title):
                    continue
                fid = short_hash("BJDClub", href)
                out.append({
                    "id": fid,
                    "src": "BJDClub",
                    "src_name": "BJD-Club 论坛",
                    "board": board_name,
                    "cat": "forum",
                    "lang": "RU",
                    "title": title,
                    "zh": gloss_zh(title),
                    "summary": f"俄语/独联体 BJD 论坛 · {board_name}",
                    "replies": 0,
                    "url": href,
                    "day": today_s,
                    "tags": tag_topic(title, board_name, ["展会活动"] if "Dollscar" in board_name else []),
                })
                kept += 1
                if kept >= 7:
                    break
        except Exception as exc:
            log(f"  BJDClub [{board_name}] err: {exc}")
    run = {"name": "BJD-Club (俄)", "cat": "forum", "status": "ok" if ok_boards else "error", "count": len(out), "note": f"{ok_boards}/{len(boards)} 板块"}
    return out, run


def crawl_doa_wiki(ps: PoliteSession, today_s: str) -> tuple[list[dict], dict]:
    """Den of Angels BJD Wiki MediaWiki API — recent community edits & measurements."""
    url = "https://denofangels.com/doawiki/api.php?action=query&list=recentchanges&rcnamespace=0&rcprop=title|timestamp|comment&rclimit=12&format=json"
    out: list[dict] = []
    try:
        r = ps.get(url, ua=BROWSER_UA, check_robots=False)
        changes = r.json().get("query", {}).get("recentchanges") or []
        seen_titles: set[str] = set()
        for rc in changes:
            title = squash(rc.get("title", ""))
            if not title or title in seen_titles:
                continue
            seen_titles.add(title)
            day = (rc.get("timestamp") or today_s)[:10]
            page_url = "https://denofangels.com/doawiki/index.php?title=" + urllib.parse.quote(title.replace(" ", "_"))
            comment = squash(rc.get("comment", ""))
            fid = short_hash("DoAWiki", title)
            out.append({
                "id": fid,
                "src": "DoAWiki",
                "src_name": "DoA BJD Wiki",
                "board": "社区百科修订",
                "cat": "wiki",
                "lang": "EN",
                "title": title,
                "zh": "",
                "summary": comment[:140] or "Den of Angels 社区维基词条更新（娃社档案/素体测量/树脂配对）",
                "replies": 0,
                "url": page_url,
                "day": day,
                "tags": tag_topic(title, comment, ["素体与配头"]),
            })
        return out, {"name": "DoA BJD Wiki", "cat": "wiki", "status": "ok", "count": len(out), "note": ""}
    except Exception as exc:
        log(f"  DoAWiki err: {exc}")
        return [], {"name": "DoA BJD Wiki", "cat": "wiki", "status": "error", "count": 0, "note": type(exc).__name__}


def crawl_volks_news(ps: PoliteSession, today_s: str) -> tuple[list[dict], dict]:
    """Volks Dollfie Official News & Blog (JP)."""
    out: list[dict] = []
    try:
        r = ps.get("https://dollfie.volks.co.jp/blog/", ua=BROWSER_UA)
        r.encoding = "utf-8"
        soup = BeautifulSoup(r.text, "html.parser")
        seen: set[str] = set()
        for a in soup.select("a[href*='/blog/202']")[:18]:
            href = urllib.parse.urljoin("https://dollfie.volks.co.jp/", a.get("href") or "")
            title = squash(a.get_text(" "))
            if not title or len(title) < 6 or href in seen:
                continue
            seen.add(href)
            m_d = re.search(r"/blog/(202\d)/(\d{2})/(\d{2})/", href)
            day = f"{m_d.group(1)}-{m_d.group(2)}-{m_d.group(3)}" if m_d else today_s
            img_el = a.select_one("img") or (a.parent.select_one("img") if a.parent else None)
            img = urllib.parse.urljoin(href, img_el["src"]) if img_el and img_el.get("src") else ""
            fid = short_hash("VolksBlog", href)
            thumb = save_forum_thumb(ps.s, fid, img, href) if img else ""
            out.append({
                "id": fid,
                "src": "VolksBlog",
                "src_name": "Volks Dollfie 官博",
                "board": "Super Dollfie / DD",
                "cat": "official",
                "lang": "JA",
                "title": title[:110],
                "zh": gloss_zh(title),
                "summary": "Volks 官方 Dollfie 博客动态（SD/DD新品、Dolpa展会、天使之里限定）",
                "replies": 0,
                "url": href,
                "day": day,
                "img": img,
                "thumb": thumb,
                "tags": tag_topic(title, "Volks Dollfie", ["胶皮与MJD"]),
            })
            if len(out) >= 8:
                break
        return out, {"name": "Volks 官博", "cat": "official", "status": "ok", "count": len(out), "note": ""}
    except Exception as exc:
        log(f"  VolksBlog err: {exc}")
        return [], {"name": "Volks 官博", "cat": "official", "status": "error", "count": 0, "note": type(exc).__name__}


def crawl_rss_feed(ps: PoliteSession, key: str, name: str, cat: str, lang: str, url: str, today_s: str, limit: int = 10) -> tuple[list[dict], dict]:
    out: list[dict] = []
    try:
        r = ps.get(url, ua=USER_AGENT, check_robots=False)
        root = ET.fromstring(r.content)
        entries = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1].lower() in ("item", "entry")]
        for entry in entries[:limit]:
            title = ""
            link = ""
            desc = ""
            pub = ""
            for ch in entry:
                tg = ch.tag.rsplit("}", 1)[-1].lower()
                if tg == "title" and ch.text and not title:
                    title = squash(ch.text)
                elif tg == "link" and not link:
                    link = (ch.attrib.get("href") or ch.text or "").strip()
                elif tg in ("description", "summary", "encoded", "content") and ch.text and not desc:
                    desc = ch.text
                elif tg in ("pubdate", "published", "updated", "date") and ch.text and not pub:
                    pub = ch.text.strip()
            if not title or not link.startswith("http"):
                continue
            day = today_s
            try:
                dt = email.utils.parsedate_to_datetime(pub)
                if dt:
                    day = dt.astimezone(BEIJING).date().isoformat()
            except Exception:
                m_iso = re.search(r"202\d-\d{2}-\d{2}", pub)
                if m_iso:
                    day = m_iso.group(0)
            summary = strip_html(desc, limit=160)
            m_img = re.search(r'src=["\'](https://[^"\']+\.(?:jpe?g|png|webp))', desc or "", re.I)
            img = m_img.group(1) if m_img else ""
            fid = short_hash(key, link)
            thumb = save_forum_thumb(ps.s, fid, img, link) if img else ""
            out.append({
                "id": fid,
                "src": key,
                "src_name": name,
                "board": FORUM_CATS.get(cat, ""),
                "cat": cat,
                "lang": lang,
                "title": title,
                "zh": gloss_zh(title),
                "summary": summary if summary != title else "",
                "replies": 0,
                "url": link,
                "day": day,
                "img": img,
                "thumb": thumb,
                "tags": tag_topic(title, summary),
            })
        return out, {"name": name, "cat": cat, "status": "ok", "count": len(out), "note": ""}
    except Exception as exc:
        log(f"  RSS {key} err: {exc}")
        return [], {"name": name, "cat": cat, "status": "error", "count": 0, "note": type(exc).__name__}


def crawl_legenddoll_notices_and_events(ps: PoliteSession, today: date) -> tuple[list[dict], list[dict], dict]:
    """Fetch LegendDoll /news (factory PSAs) and /activity (company discount events & deadlines)."""
    today_s = today.isoformat()
    notices: list[dict] = []
    company_events: list[dict] = []
    ok = 0

    # 1. /news -> factory/shipping notices
    try:
        r = ps.get("https://www.legenddoll.net/news", ua=BROWSER_UA)
        ok += 1
        soup = BeautifulSoup(r.text, "html.parser")
        seen: set[str] = set()
        for a in soup.select("a[href*='news-'], a[href*='blog-']"):
            href = urllib.parse.urljoin("https://www.legenddoll.net/", a.get("href") or "")
            title = squash(a.get_text(" "))
            if not title or len(title) < 8 or href in seen or "instagram" in title.lower():
                continue
            seen.add(href)
            fid = short_hash("LegendDollNews", href)
            notices.append({
                "id": fid,
                "src": "LegendDollNews",
                "src_name": "LegendDoll 官方公告",
                "board": "厂务与物流通知",
                "cat": "dealer",
                "lang": "EN",
                "title": title,
                "zh": gloss_zh(title),
                "summary": "大型综合 BJD 代理厂务/出货/体妆变动通知",
                "replies": 0,
                "url": href,
                "day": today_s,
                "tags": tag_topic(title, "notice", ["娃社预警"]),
            })
            if len(notices) >= 8:
                break
    except Exception as exc:
        log(f"  LegendDoll /news err: {exc}")

    # 2. /activity -> company discount events with deadlines
    try:
        r = ps.get("https://www.legenddoll.net/activity", ua=BROWSER_UA)
        ok += 1
        soup = BeautifulSoup(r.text, "html.parser")
        seen_ev: set[str] = set()
        for a in soup.select("a[href*='activity-']"):
            href = urllib.parse.urljoin("https://www.legenddoll.net/", a.get("href") or "")
            txt = squash(a.get_text(" "))
            if not txt or len(txt) < 10 or href in seen_ev:
                continue
            # Avoid duplicate identical title pointing to two activity IDs
            norm_t = re.sub(r"\s+", " ", txt.lower())[:50]
            if norm_t in seen_ev:
                continue
            seen_ev.add(href)
            seen_ev.add(norm_t)
            end_d = parse_event_end(txt, today)
            left = day_delta(end_d, today) if end_d else None
            if left is not None and left < -1:
                continue
            disc_m = re.search(r"(\d+%\s*OFF)", txt, re.I)
            sev = "high" if (left is not None and left <= 3) else "med"
            ev_id = short_hash("ld_event", norm_t)
            company_events.append({
                "id": ev_id,
                "day": today_s,
                "type": "company_event",
                "severity": sev,
                "k": "",
                "name": re.split(r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d", txt, maxsplit=1, flags=re.I)[0].strip()[:85],
                "maker": txt.split("Event")[0].strip()[:30] if "Event" in txt else "",
                "title": (f"剩 {left} 天截单 · " if (left is not None and left >= 0) else "") + (disc_m.group(1).upper() if disc_m else "娃社限时活动"),
                "detail": txt[:150],
                "end_date": end_d,
                "left": left,
                "url": href,
                "src": "LegendDoll",
            })
            if len(company_events) >= 16:
                break
    except Exception as exc:
        log(f"  LegendDoll /activity err: {exc}")

    run = {"name": "LegendDoll 公告/活动", "cat": "dealer", "status": "ok" if ok else "error", "count": len(notices) + len(company_events), "note": f"{len(company_events)} 活动 · {len(notices)} 公告"}
    return notices, company_events, run


# --------------------------------------------------------------------------
# 2. Release Alerts + Snapshot Diffing + Forum PSA Elevation


def load_releases() -> list[dict[str, str]]:
    if not RELEASES_CSV.exists():
        return []
    with RELEASES_CSV.open(newline="", encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def build_alerts(releases: list[dict[str, str]], forum_items: list[dict], company_events: list[dict], prev_snap: dict, today: date) -> list[dict]:
    today_s = today.isoformat()
    events: list[dict] = list(company_events)
    seen = {e["id"] for e in events}

    def push(ev: dict) -> None:
        if ev["id"] in seen:
            return
        seen.add(ev["id"])
        events.append(ev)

    prev_rows = (prev_snap or {}).get("rows") or {}

    for r in releases:
        rk = f"{r['source']}/{r['id']}"
        old = prev_rows.get(rk)
        # Snapshot diffs (price drop / sold out / restock)
        if old:
            if old.get("currency") and old.get("currency") == r.get("currency"):
                try:
                    p0, p1 = float(old.get("price") or 0), float(r.get("price") or 0)
                    if p0 > 0 and p1 > 0 and (p1 - p0) / p0 <= -0.05:
                        pct = round((p0 - p1) / p0 * 100)
                        push({
                            "id": short_hash("pdrop", rk, str(p1)),
                            "day": today_s,
                            "type": "price_drop",
                            "severity": "high" if pct >= 12 else "med",
                            "k": rk,
                            "name": r["name"],
                            "maker": r.get("brand", ""),
                            "img": r.get("thumb", ""),
                            "title": f"{r['source']} 降价 -{pct}%",
                            "detail": f"{int(p0)} → {int(p1)} {r['currency']}",
                            "url": r["url"],
                            "src": r["source"],
                        })
                except ValueError:
                    pass
            if "预订已满" not in old.get("status", "") and "预订已满" in r.get("status", ""):
                push({
                    "id": short_hash("sold", rk, today_s),
                    "day": today_s,
                    "type": "sold_out",
                    "severity": "high",
                    "k": rk,
                    "name": r["name"],
                    "maker": r.get("brand", ""),
                    "img": r.get("thumb", ""),
                    "title": f"{r['source']} 新转售罄",
                    "detail": f"状态更新：{r.get('status')}",
                    "url": r["url"],
                    "src": r["source"],
                })

        # Closing soon preorders (<= 14 days)
        pe = r.get("preorder_end") or ""
        if pe:
            left = day_delta(pe, today)
            if left is not None and 0 <= left <= 14:
                lbl = "今天截单" if left == 0 else "明天截单" if left == 1 else f"剩 {left} 天截单"
                push({
                    "id": short_hash("close", rk, pe),
                    "day": today_s,
                    "type": "closing_soon",
                    "severity": "high" if left <= 3 else "med",
                    "k": rk,
                    "name": r["name"],
                    "maker": r.get("brand", ""),
                    "img": r.get("thumb", ""),
                    "title": f"{lbl}（{pe[5:]}）",
                    "detail": f"{r.get('brand') or r['source']} · {r.get('event_note') or r.get('status')}",
                    "end_date": pe,
                    "left": left,
                    "url": r["url"],
                    "src": r["source"],
                })

        # Brand new standalone bodies!
        if r.get("category") == "body":
            push({
                "id": short_hash("newbody", rk),
                "day": r.get("first_seen") or today_s,
                "type": "new_body",
                "severity": "high",
                "k": rk,
                "name": r["name"],
                "maker": r.get("brand", ""),
                "img": r.get("thumb", ""),
                "title": f"全新单售素体上架（{r.get('size_class') or r.get('height_cm') or r['source']}）",
                "detail": f"{r.get('brand') or r['source']} · {r.get('price') + ' ' + r.get('currency') if r.get('price') else '点击查看规格与官图'}",
                "url": r["url"],
                "src": r["source"],
            })

        # In-stock limited dolls
        if "现货" in r.get("status", "") and ("限定" in r.get("status", "") or re.search(r"\bLE\d+\b|exclusive|full\s*set", r["name"], re.I)):
            push({
                "id": short_hash("instock", rk),
                "day": r.get("first_seen") or today_s,
                "type": "limited_stock",
                "severity": "med",
                "k": rk,
                "name": r["name"],
                "maker": r.get("brand", ""),
                "img": r.get("thumb", ""),
                "title": f"{r['source']} 限量现货放出",
                "detail": f"{r.get('brand') or 'BJD'} · {r.get('price') + ' ' + r.get('currency') if r.get('price') else ''}",
                "url": r["url"],
                "src": r["source"],
            })

    # Elevate high-value forum PSAs (brand closures, wait-time warnings, shipping/blushing notices)
    for fi in forum_items:
        if "娃社预警" in (fi.get("tags") or []):
            push({
                "id": short_hash("psa", fi["id"]),
                "day": fi.get("day") or today_s,
                "type": "forum_psa",
                "severity": "high" if re.search(r"iple|dollshe|den\s*of\s*angels|dhl|blush", fi["title"], re.I) else "med",
                "k": "",
                "name": fi.get("zh") or fi["title"],
                "maker": fi["src_name"],
                "img": fi.get("thumb", ""),
                "title": f"社区预警 · {fi['src_name']}",
                "detail": fi["title"] if fi.get("zh") else fi.get("summary", ""),
                "url": fi["url"],
                "src": fi["src_name"],
            })

    sev_rank = {"high": 0, "med": 1, "low": 2}
    events.sort(key=lambda e: (sev_rank.get(e.get("severity", "low"), 2), e.get("left") if e.get("left") is not None else 999, e.get("day", "")), reverse=False)
    # Keep high-priority & newest first cleanly
    events.sort(key=lambda e: (e.get("day", ""), -sev_rank.get(e.get("severity", "low"), 2)), reverse=True)
    return events[:160]


# --------------------------------------------------------------------------
# 3. Optional AI Translation & Weekly BJD Intelligence Brief


def maybe_ai_enhance(brief: dict, forum_items: list[dict]) -> dict:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        return brief
    base_url = (os.environ.get("LLM_BASE_URL") or DEFAULT_LLM_BASE_URL).rstrip("/")
    model = os.environ.get("LLM_MODEL") or DEFAULT_LLM_MODEL

    untranslated = [fi for fi in forum_items if not fi.get("zh") and fi.get("lang") in ("EN", "FR", "RU", "JA")][:18]
    prompt_payload = {
        "stats": brief["stats"],
        "top_releases": [h["title"] for h in brief.get("highlights", [])[:6]],
        "top_events": [f"{e['name']} ({e['title']})" for e in brief.get("alerts", [])[:5]],
        "forum_titles": [{"id": fi["id"], "lang": fi["lang"], "src": fi["src_name"], "title": fi["title"]} for fi in untranslated],
    }
    sys_prompt = (
        "你是资深 BJD/MJD 娃娃行业情报编辑。请输出严格 JSON："
        '{"overview":"80-130字中文周报导语，提炼本周BJD新品、新素体、海外论坛热议与娃社预警",'
        '"translations":{"<id>":"简洁自然中文标题（保留品牌原名）"}}'
    )
    try:
        r = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": json.dumps(prompt_payload, ensure_ascii=False)},
                ],
            },
            timeout=35,
        )
        r.raise_for_status()
        parsed = json.loads(r.json()["choices"][0]["message"]["content"])
        if parsed.get("overview"):
            brief["overview"] = squash(parsed["overview"])
            brief["mode"] = "ai"
            brief["model"] = model
        trans = parsed.get("translations") or {}
        for fi in forum_items:
            if fi["id"] in trans and trans[fi["id"]]:
                fi["zh"] = squash(str(trans[fi["id"]]))
    except Exception as exc:
        log(f"  LLM enhance skipped ({exc})")
    return brief


def build_brief(releases: list[dict[str, str]], bodies: list[dict], forum_items: list[dict], events: list[dict], now: datetime) -> dict:
    today = now.date()
    week_cut = (today - timedelta(days=6)).isoformat()
    week_rel = [r for r in releases if (r.get("first_seen") or "") >= week_cut]
    if len(week_rel) < 10:
        week_rel = releases[:40]

    new_bodies = [r for r in releases if r.get("category") == "body"]
    active_events = [e for e in events if e.get("type") in ("company_event", "closing_soon")]
    psa_count = sum(1 for e in events if e.get("type") == "forum_psa")

    # Top 5 visual highlights (prefer items with local thumbnails, mix of body/fullset/mjd)
    scored = []
    for r in week_rel:
        sc = 0
        if r.get("thumb"):
            sc += 40
        if r.get("category") == "body":
            sc += 35
        elif r.get("category") in ("fullset", "fantasy"):
            sc += 20
        elif r.get("category") == "mjd":
            sc += 18
        if r.get("event_note"):
            sc += 12
        if r.get("preorder_end"):
            sc += 10
        if r.get("brand"):
            sc += 8
        sc += int(r.get("wants") or 0) + int(r.get("follows") or 0)
        scored.append((sc, r))
    scored.sort(key=lambda x: (x[0], x[1].get("first_seen", "")), reverse=True)

    highlights = []
    used_brands: Counter[str] = Counter()
    for _, r in scored:
        b = r.get("brand") or r["source"]
        if used_brands[b] >= 2 and len(highlights) < 5:
            continue
        used_brands[b] += 1
        badge = "新素体" if r.get("category") == "body" else (r.get("event_note") or ("现货" if "现货" in r.get("status", "") else r.get("doll_type") or "新品"))
        tone = "due" if r.get("category") == "body" else ("soon" if r.get("event_note") else "ok")
        highlights.append({
            "k": f"{r['source']}/{r['id']}",
            "title": r["name"],
            "brand": r.get("brand", ""),
            "size": r.get("size_class", ""),
            "day": r.get("first_seen", ""),
            "badge": badge[:10],
            "tone": tone,
            "price": f"{r['price']} {r['currency']}" if r.get("price") else "",
        })
        if len(highlights) >= 5:
            break

    # Top forum picks (prioritize PSA + high-reply threads + fresh news)
    f_scored = sorted(
        forum_items,
        key=lambda x: (
            30 if "娃社预警" in (x.get("tags") or []) else 0,
            min(int(x.get("replies") or 0), 80),
            15 if x.get("cat") == "forum" else 5,
            x.get("day", ""),
        ),
        reverse=True,
    )
    forum_picks = [
        {
            "id": x["id"],
            "title": x.get("zh") or x["title"],
            "orig": x["title"] if x.get("zh") else "",
            "src": x["src_name"],
            "cat": x["cat"],
            "lang": x.get("lang", ""),
            "tags": x.get("tags", []),
            "url": x["url"],
            "thumb": x.get("thumb", ""),
            "replies": x.get("replies", 0),
        }
        for x in f_scored[:5]
    ]

    brand_counts = Counter(r.get("brand") for r in week_rel if r.get("brand")).most_common(6)
    size_counts = Counter(r.get("size_class") for r in week_rel if r.get("size_class")).most_common(5)

    overview = (
        f"本期收录 {len(week_rel)} 条 BJD/MJD 近期新品（含 {len(new_bodies)} 款单售素体动态），"
        f"深挖全球 {len({x['src'] for x in forum_items})} 个 BJD 论坛与情报源共 {len(forum_items)} 篇社区热议，"
        f"监测到 {len(active_events)} 场活跃娃社折扣/临期截单及 {psa_count} 条社区预警。"
        f"素体图鉴库已扩充至 {len(bodies)} 款实测身体档案，支持脖围速配与四体并排对比。"
    )

    return {
        "mode": "rule",
        "generated_at": now.strftime("%Y-%m-%d %H:%M"),
        "range": f"{week_cut[5:]} ~ {today.isoformat()[5:]}",
        "overview": overview,
        "stats": {
            "releases_total": len(releases),
            "releases_week": len(week_rel),
            "bodies_total": len(bodies),
            "forums_total": len(forum_items),
            "events_active": len(active_events),
            "psa_count": psa_count,
        },
        "top_brands": brand_counts,
        "top_sizes": size_counts,
        "highlights": highlights,
        "alerts": events[:5],
        "forum_picks": forum_picks,
    }


def push_telegram(brief: dict, force: bool = False) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_ids = [c.strip() for c in os.environ.get("TELEGRAM_CHAT_ID", "").split(",") if c.strip()]
    if not token or not chat_ids:
        return False
    today_s = datetime.now(BEIJING).date().isoformat()
    state = read_json(RADAR_STATE_PATH, {})
    if not force and state.get("last_push_day") == today_s:
        return False
    site = os.environ.get("SITE_URL") or DEFAULT_SITE_URL
    st = brief.get("stats") or {}
    lines = [
        f"<b>🎭 BJD 情报与素体周报 · {today_s}</b>",
        html.escape(brief.get("overview", "")),
        "",
        "<b>✨ 重点新品</b>",
    ]
    for h in brief.get("highlights", [])[:5]:
        link = f"{site}#item={urllib.parse.quote(h['k'])}"
        lines.append(f"• <a href=\"{link}\">{html.escape(h['title'])}</a> [{html.escape(h.get('badge', ''))}]")
    if brief.get("forum_picks"):
        lines.append("\n<b>💬 全球论坛深挖</b>")
        for fp in brief["forum_picks"][:4]:
            lines.append(f"• [{html.escape(fp['src'])}] <a href=\"{html.escape(fp['url'])}\">{html.escape(fp['title'])}</a>")
    lines.append(f"\n🔗 <a href=\"{site}\">打开网页</a> · <a href=\"{site}#tab=bodies\">素体对比库({st.get('bodies_total', 0)})</a> · <a href=\"{site}#tab=forums\">论坛深挖</a> · <a href=\"{site}#tab=events\">折扣截单</a>")
    text = "\n".join(lines)
    thread_id = os.environ.get("TELEGRAM_THREAD_ID", "").strip()
    ok = False
    for cid in chat_ids:
        payload = {"chat_id": cid, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
        if thread_id.isdigit():
            payload["message_thread_id"] = int(thread_id)
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json=payload, timeout=15)
            if r.ok:
                ok = True
        except Exception as exc:
            log(f"  Telegram push error: {exc}")
    if ok:
        state["last_push_day"] = today_s
        write_json(RADAR_STATE_PATH, state)
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--push-only", action="store_true")
    ap.add_argument("--force-push", action="store_true")
    args = ap.parse_args()

    if args.push_only:
        brief = read_json(BRIEF_PATH, {})
        if brief:
            push_telegram(brief, force=args.force_push)
        return

    now = datetime.now(BEIJING)
    today = now.date()
    today_s = today.isoformat()

    ps = PoliteSession()
    runs: dict[str, dict] = {}
    fresh_forums: list[dict] = []

    log("[radar] crawling global BJD forums & community sources...")
    dd_items, runs["DollDreaming"] = crawl_dolldreaming(ps, today_s)
    fresh_forums.extend(dd_items)
    log(f"  DollDreaming: {len(dd_items)}")

    mc_items, runs["MaterielCeleste"] = crawl_materielceleste(ps, today_s)
    fresh_forums.extend(mc_items)
    log(f"  MaterielCeleste: {len(mc_items)}")

    ru_items, runs["BJDClub"] = crawl_bjdclub(ps, today_s)
    fresh_forums.extend(ru_items)
    log(f"  BJDClub: {len(ru_items)}")

    doa_items, runs["DoAWiki"] = crawl_doa_wiki(ps, today_s)
    fresh_forums.extend(doa_items)
    log(f"  DoAWiki: {len(doa_items)}")

    vk_items, runs["VolksBlog"] = crawl_volks_news(ps, today_s)
    fresh_forums.extend(vk_items)
    log(f"  VolksBlog: {len(vk_items)}")

    ld_notices, ld_events, runs["LegendDollNews"] = crawl_legenddoll_notices_and_events(ps, today)
    fresh_forums.extend(ld_notices)
    log(f"  LegendDoll notices={len(ld_notices)}, events={len(ld_events)}")

    for key, name, cat, lang, feed_url in (
        ("BJDivasBlog", "BJDivas 博客", "dealer", "EN", "https://bjdivas.com/feed/"),
        ("DenverDollBlog", "Denver Doll 博客", "dealer", "EN", "https://www.denverdoll.com/feed/"),
        ("BJDCollectasy", "BJD Collectasy 速报", "media", "EN", "https://bjdcollectasy.com/feed/"),
        ("DollyInsider", "DollyInsider 速报", "media", "EN", "https://www.dollyinsider.com/feed/"),
    ):
        fi, runs[key] = crawl_rss_feed(ps, key, name, cat, lang, feed_url, today_s, limit=10)
        fresh_forums.extend(fi)
        log(f"  {key}: {len(fi)}")

    # Merge with rolling 60-day history (preserving any existing AI zh translations)
    prev_forums = read_json(FORUMS_PATH, {}).get("items", [])
    cutoff = (today - timedelta(days=60)).isoformat()
    by_id: dict[str, dict] = {x["id"]: x for x in prev_forums if x.get("id") and (x.get("day") or "") >= cutoff}
    for x in fresh_forums:
        old = by_id.get(x["id"])
        if old:
            if not x.get("zh") and old.get("zh"):
                x["zh"] = old["zh"]
            if not x.get("thumb") and old.get("thumb"):
                x["thumb"] = old["thumb"]
        by_id[x["id"]] = x

    merged_forums = sorted(
        by_id.values(),
        key=lambda x: (x.get("day", ""), int(x.get("replies") or 0), 1 if "娃社预警" in (x.get("tags") or []) else 0),
        reverse=True,
    )[:220]

    releases = load_releases()
    bodies = read_json(BODIES_JSON, [])
    prev_snap = read_json(SNAPSHOT_PATH, {})
    events = build_alerts(releases, merged_forums, ld_events, prev_snap, today)
    brief = build_brief(releases, bodies, merged_forums, events, now)
    brief = maybe_ai_enhance(brief, merged_forums)

    write_json(FORUMS_PATH, {
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "cats": FORUM_CATS,
        "runs": runs,
        "items": merged_forums,
    })
    write_json(EVENTS_PATH, {
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "types": EVENT_TYPES,
        "items": events,
    })
    write_json(BRIEF_PATH, brief)

    # Save snapshot for next run diffing
    snap_rows = {
        f"{r['source']}/{r['id']}": {
            "price": r.get("price", ""),
            "currency": r.get("currency", ""),
            "status": r.get("status", ""),
            "preorder_end": r.get("preorder_end", ""),
        }
        for r in releases
    }
    write_json(SNAPSHOT_PATH, {"day": today_s, "rows": snap_rows})

    if not args.no_push:
        push_telegram(brief, force=args.force_push)

    ok_n = sum(1 for v in runs.values() if v.get("status") == "ok")
    log(f"Radar done: {len(merged_forums)} forum/intel items ({ok_n}/{len(runs)} sources ok), {len(events)} events/alerts, brief={brief['mode']}")


if __name__ == "__main__":
    main()
