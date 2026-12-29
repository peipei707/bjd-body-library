(() => {
  "use strict";

  const DATA = JSON.parse(document.getElementById("bjd-data").textContent);
  const CATS = DATA.cats || {};
  const CAT_ORDER = Object.keys(CATS);
  const SIZES = DATA.sizes || ["叔叔体", "三分", "大四分", "四分", "六分", "八分", "十二分", "其他"];
  const RELEASES = DATA.releases || [];
  const BODIES = DATA.bodies || [];
  const BRANDS = DATA.brands || {};
  const FORUMS_META = DATA.forums || {};
  const FORUMS = FORUMS_META.items || [];
  const FORUM_CATS = FORUMS_META.cats || { forum: "海外论坛", official: "官方公告", media: "情报媒体", dealer: "代理快讯", wiki: "百科词条" };
  const FORUM_TAGS = ["新品爆料", "素体与配头", "肤色与树脂", "娃社预警", "展会活动", "胶皮与MJD"];
  const EVENTS_META = DATA.events || {};
  const EVENTS = EVENTS_META.items || [];
  const EVENT_TYPES = EVENTS_META.types || {
    company_event: "娃社折扣", closing_soon: "临期截单", new_body: "全新素体",
    forum_psa: "社区预警", limited_stock: "限量现货", price_drop: "降价变动", sold_out: "新转售罄",
  };
  const BRIEF = DATA.brief || null;
  const DAYS = DATA.days || [];
  const DAYSET = new Set(DAYS.map((d) => d.day));

  const SOURCES = {
    HPOI: "HPOI 娃娃人偶", BJDivas: "BJDivas", DenverDoll: "Denver Doll",
    LegendDoll: "LegendDoll", ACBJD: "Alice's Collections",
    BJDCollectasy: "BJD Collectasy", DollyInsider: "DollyInsider",
  };
  const UNIT = { JPY: "日元", USD: "美元", EUR: "欧元", CNY: "元" };
  const GENDER_LABEL = { male: "男体", female: "女体", neutral: "中性/幼体" };
  const REGION_LABEL = { CN: "中国 CN", KR: "韩国 KR", JP: "日本 JP", WEST: "欧美俄" };
  const BRAND_STATUS = {
    active: { label: "活跃品牌", cls: "ok" },
    indie: { label: "独立艺术社", cls: "brand" },
    warn: { label: "风险预警", cls: "due" },
    classic: { label: "经典/已闭社", cls: "" },
  };
  const NECK_PRESETS = [
    { id: "all", label: "全部脖围", sub: "不限" },
    { id: "tiny", label: "≤ 4.5cm", sub: "1/12 · 八分", min: 0, max: 4.5 },
    { id: "sixth", label: "4.5–6.5cm", sub: "六分 YoSD", min: 4.5, max: 6.5 },
    { id: "msd", label: "6.5–8.2cm", sub: "四分 · 大四分", min: 6.5, max: 8.2 },
    { id: "sd", label: "8.2–10.5cm", sub: "三分 SD/DD", min: 8.2, max: 10.5 },
    { id: "uncle", label: "10.5–12cm", sub: "70–73 叔体", min: 10.5, max: 12.0 },
    { id: "giant", label: "12cm+", sub: "75–80 壮叔", min: 12.0, max: 30.0 },
  ];

  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const say = (tag, cls, text) => {
    const n = el(tag, cls, text);
    if (/[぀-ヿ]/.test(text || "")) n.lang = "ja";
    return n;
  };
  const fmt = (n) => Number(n).toLocaleString("en-US");
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
  const plainClick = (e) => e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
  const store = {
    get(key, fallback) {
      try { const raw = localStorage.getItem(key); return raw == null ? fallback : JSON.parse(raw); }
      catch (e) { return fallback; }
    },
    set(key, val) {
      try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) {}
    },
  };
  const ICONS = {
    heart: '<path d="M12 20.3s-7.4-4.3-7.4-10A4.2 4.2 0 0 1 12 7.7a4.2 4.2 0 0 1 7.4 2.6c0 5.7-7.4 10-7.4 10z"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    prev: '<path d="m14.5 6-6 6 6 6"/>',
    next: '<path d="m9.5 6 6 6-6 6"/>',
    out: '<path d="M8 16l8.5-8.5M9.5 7.5h7v7"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
    auto: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/>',
  };
  const icon = (name) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = ICONS[name];
    return svg;
  };

  // ---- Beijing dates
  const WEEK = "日一二三四五六";
  const bj = new Date(Date.now() + 8 * 3600e3);
  const TODAY = Date.UTC(bj.getUTCFullYear(), bj.getUTCMonth(), bj.getUTCDate());
  const parseDay = (s) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || "");
    return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) : NaN;
  };
  const daysTo = (s) => {
    const t = parseDay(s);
    return Number.isNaN(t) ? null : Math.round((t - TODAY) / 864e5);
  };
  const md = (s) => {
    const m = /^\d{4}-(\d{2})-(\d{2})/.exec(s || "");
    return m ? `${+m[1]}/${+m[2]}` : s || "";
  };
  const dayInfo = (s) => {
    const d = new Date(parseDay(s));
    const gap = daysTo(s);
    const wk = "周" + WEEK[d.getUTCDay()];
    return {
      md: `${d.getUTCMonth() + 1}/${d.getUTCDate()}`,
      near: gap === 0 ? "今天" : gap === -1 ? "昨天" : wk,
      dateLabel: `${d.getUTCMonth() + 1}月${d.getUTCDate()}日`,
      wk,
      long: `${d.getUTCMonth() + 1}月${d.getUTCDate()}日 ${wk}`,
    };
  };
  const leftText = (n) => (n < 0 ? "已截单" : n === 0 ? "今天截单" : n === 1 ? "明天截单" : `剩 ${n} 天`);

  // ---- prepare releases & bodies
  const relByKey = new Map();
  const relItems = RELEASES.map((r, idx) => {
    const flags = new Set(r.flags || []);
    const left = r.pe ? daysTo(r.pe) : null;
    const yuan = r.cur === "CNY" ? r.price : (r.cny != null ? r.cny : null);
    const it = {
      ...r, _kind: "release", idx, flagSet: flags,
      left: left != null && left >= 0 ? left : null,
      yuan,
      srcs: (r.offers || []).map((o) => o.s),
      hay: [r.name, r.alt, r.brand, CATS[r.cat], r.dtype, r.mat, r.sc, r.ev, r.sum].filter(Boolean).join(" ").toLowerCase(),
    };
    for (const k of (r.keys || [r.k])) relByKey.set(k, it);
    return it;
  });

  const bodyById = new Map();
  const bodyItems = BODIES.map((b, idx) => {
    const sp = b.specs || {};
    const reg = ["CN", "KR", "JP"].includes(b.country) ? b.country : "WEST";
    const it = {
      ...b, _kind: "body", idx, reg,
      neck: sp.neck_cm != null ? Number(sp.neck_cm) : null,
      hasImg: Boolean(b.img),
      hay: [b.name, b.name_cn, b.brand, b.brand_cn, b.sc, b.type, b.mat, b.country,
        ...(b.styles || []), ...(b.bust || []), sp.joint, ...(sp.skins || []), b.hybrid, b.notes]
        .filter(Boolean).join(" ").toLowerCase(),
    };
    bodyById.set(b.id, it);
    return it;
  });

  const brandBodyCounts = new Map();
  for (const b of bodyItems) brandBodyCounts.set(b.brand, (brandBodyCounts.get(b.brand) || 0) + 1);

  // ---- favourites & body comparison set
  const favRel = store.get("bjd-fav-rel", {}) || {};
  const favBody = store.get("bjd-fav-body", {}) || {};
  const isFavRel = (it) => (it.keys || [it.k]).some((k) => Object.prototype.hasOwnProperty.call(favRel, k));
  const isFavBody = (b) => Object.prototype.hasOwnProperty.call(favBody, b.id);
  const favTotal = () => Object.keys(favRel).length + Object.keys(favBody).length;

  const compareIds = new Set(store.get("bjd-compare", []) || []);
  for (const id of [...compareIds]) if (!bodyById.has(id)) compareIds.delete(id);

  function saveCompare() {
    store.set("bjd-compare", [...compareIds]);
    renderCompareDock();
    for (const btn of document.querySelectorAll(".cmp-btn")) {
      const on = compareIds.has(btn.dataset.bid);
      btn.setAttribute("aria-pressed", String(on));
      btn.textContent = on ? "✓ 已选对比" : "+ 对比";
    }
  }
  function toggleCompare(bid) {
    if (compareIds.has(bid)) {
      compareIds.delete(bid);
      toast("已移出对比清单");
    } else {
      if (compareIds.size >= 4) {
        toast("最多同时对比 4 款素体，请先移出一款");
        return;
      }
      compareIds.add(bid);
      toast(`已加入对比（${compareIds.size}/4）`);
    }
    saveCompare();
  }

  function toggleFavRel(it) {
    const on = !isFavRel(it);
    for (const k of (it.keys || [it.k])) delete favRel[k];
    if (on) favRel[it.k] = { k: it.k, name: it.name, brand: it.brand, img: it.img, day: it.day, price: it.price, cur: it.cur, cny: it.cny };
    store.set("bjd-fav-rel", favRel);
    for (const b of document.querySelectorAll('.fav[data-kind="release"]')) if (b.dataset.key === it.k) paintFav(b, on);
    toast(on ? "已收藏新品" : "已取消收藏");
    renderTabs();
    if (state.tab === "fav") render();
  }
  function toggleFavBody(b) {
    const on = !isFavBody(b);
    if (on) favBody[b.id] = 1; else delete favBody[b.id];
    store.set("bjd-fav-body", favBody);
    for (const btn of document.querySelectorAll('.fav[data-kind="body"]')) if (btn.dataset.key === b.id) paintFav(btn, on);
    toast(on ? "已收藏素体" : "已取消收藏");
    renderTabs();
    if (state.tab === "fav") render();
  }
  const paintFav = (btn, on) => {
    btn.setAttribute("aria-pressed", String(on));
    btn.setAttribute("aria-label", on ? "取消收藏" : "收藏");
  };
  function favBtn(kind, key, on, fn) {
    const b = el("button", "fav");
    b.type = "button";
    b.dataset.kind = kind;
    b.dataset.key = key;
    b.append(icon("heart"));
    paintFav(b, on);
    b.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); fn(); });
    return b;
  }

  // ---- state
  const state = {
    tab: "new",
    // Releases filters
    day: DAYS.length > 1 ? "all" : (DAYS[0] ? DAYS[0].day : "all"),
    cat: "all",
    rFlags: new Set(),
    rSrc: new Set(),
    rSize: new Set(),
    rBrand: new Set(),
    rSort: "auto",
    // Bodies filters
    bSize: "all",
    bType: "all",
    bGender: "all",
    bPhotoOnly: false,
    bNeckPreset: "all",
    bNeckMin: "",
    bNeckMax: "",
    bReg: new Set(),
    bStyle: new Set(),
    bAvail: new Set(),
    bBrand: new Set(),
    bSort: "auto",
    // Forums filters
    fCat: "all",
    fTag: "",
    // Events filters
    eType: "all",
    // Brands filters
    brReg: "all",
    brStatus: "all",
    // Shared
    q: "",
    words: [],
    view: store.get("bjd-view", "grid") === "list" ? "list" : "grid",
  };

  // ---- photo frame helper (shared by releases & bodies)
  const isBrightHex = (hex) => {
    if (typeof hex !== "string" || !/^#[0-9a-f]{6}$/i.test(hex)) return false;
    const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) > 210;
  };
  function makeShot(it, opts) {
    const o = opts || {};
    const box = el("div", "shot");
    if (it && it.img) {
      if (it.fit || o.whole) box.classList.add("whole");
      const tone = (v) => typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v);
      let bright = false;
      if (tone(it.bg)) { box.style.setProperty("--frame", it.bg); bright = isBrightHex(it.bg); }
      else if (Array.isArray(it.bg) && tone(it.bg[0]) && tone(it.bg[1])) {
        box.style.setProperty("--frame", `linear-gradient(${it.bg[2] === "h" ? "90deg" : "180deg"}, ${it.bg[0]}, ${it.bg[1]})`);
        bright = isBrightHex(it.bg[0]) && isBrightHex(it.bg[1]);
      } else if (it.fit) bright = true;
      if (bright) box.dataset.bright = "1";
      const img = el("img");
      img.alt = "";
      img.decoding = "async";
      if (!o.eager) img.loading = "lazy";
      if (/^https?:\/\//i.test(it.img)) img.referrerPolicy = "no-referrer";
      img.addEventListener("error", () => fillPlaceholder(box, it, o.small), { once: true });
      img.src = it.img;
      box.append(img);
    } else {
      fillPlaceholder(box, it, o.small);
    }
    return box;
  }
  function fillPlaceholder(box, it, small) {
    box.className = "shot none";
    box.removeAttribute("data-bright");
    box.style.removeProperty("--frame");
    if (small) {
      box.replaceChildren(el("span", null, (it && it.h) ? `${it.h}cm` : "图鉴"));
      return;
    }
    const nodes = [];
    if (it && (it.brand_cn || it.brand)) nodes.push(el("em", "shot-none-maker", it.brand_cn || it.brand));
    if (it && it._kind === "body") {
      nodes.push(el("b", "shot-none-h", it.h ? `${it.h} cm` : (it.sc || "素体")));
      const sp = it.specs || {};
      const lines = [
        sp.neck_cm ? `脖围 ${sp.neck_cm}` : "",
        sp.chest_cm && sp.waist_cm && sp.hip_cm ? `${sp.chest_cm}/${sp.waist_cm}/${sp.hip_cm}` : "",
      ].filter(Boolean);
      if (lines.length) nodes.push(el("span", "shot-none-specs", lines.join(" · ")));
      nodes.push(el("span", "shot-none-sub", "已收录实测规格 · 点开查看全围度与官方链接"));
    } else {
      nodes.push(el("b", "shot-none-h", (it && it.sc) || "新品"));
      nodes.push(el("span", "shot-none-sub", "点击查看详情与原始发布页"));
    }
    box.replaceChildren(...nodes);
  }

  function priceNode(it) {
    const p = el("p", "price");
    if (it.price == null && it.price_cny == null) {
      p.append(el("span", "na", "价格见详情"));
      return p;
    }
    if (it._kind === "body") {
      if (it.price_cny) p.append(el("b", null, `≈¥${fmt(it.price_cny)}`));
      if (it.price_usd) p.append(el("span", "orig", `$${fmt(it.price_usd)}`));
      if (it.avail) p.append(el("span", "via", it.avail));
      return p;
    }
    if (it.cur === "CNY") p.append(el("b", null, `¥${fmt(it.price)}`));
    else if (it.cny != null) p.append(el("b", null, `≈¥${fmt(it.cny)}`), el("span", "orig", `${fmt(it.price)} ${UNIT[it.cur] || it.cur || ""}`));
    else p.append(el("b", null, `${fmt(it.price)} ${UNIT[it.cur] || it.cur || ""}`));
    if (it.srcs && it.srcs.length >= 2) p.append(el("span", "via", `${it.srcs.length}站`));
    return p;
  }

  // ---- rendering helpers: tabs, lede, brief strip, chips
  const TABS = [
    ["new", "新品"],
    ["bodies", "素体库"],
    ["forums", "论坛深挖"],
    ["events", "活动截单"],
    ["brands", "品牌图鉴"],
    ["fav", "收藏"],
  ];

  function switchTab(key) {
    if (state.tab === key) return;
    state.tab = key;
    render();
    if (!$("sheet").open && !$("filters").open && !$("compare-sheet").open) {
      history.replaceState(null, "", key === "new" ? location.pathname + location.search : `#tab=${key}`);
    }
  }

  function renderTabs() {
    const urgentEvents = EVENTS.filter((e) => e.severity === "high").length;
    const psaCount = FORUMS.filter((f) => (f.tags || []).includes("娃社预警")).length;
    const counts = {
      new: relItems.length,
      bodies: bodyItems.length,
      forums: FORUMS.length,
      events: EVENTS.length,
      brands: Object.keys(BRANDS).length,
      fav: favTotal(),
    };
    const box = $("tabs");
    box.replaceChildren();
    for (const [key, label] of TABS) {
      const b = el("button", "tab", label);
      b.type = "button";
      b.dataset.tab = key;
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", String(state.tab === key));
      if (counts[key]) {
        const n = el("span", "n", String(counts[key]));
        if ((key === "events" && urgentEvents > 0) || (key === "forums" && psaCount > 0)) n.classList.add("urgent");
        b.append(n);
      }
      b.addEventListener("click", () => switchTab(key));
      box.append(b);
    }
  }

  function setFacts(parts) {
    const p = $("subline");
    p.replaceChildren();
    for (const part of parts.filter(Boolean)) {
      const s = el("span");
      if (typeof part === "string") s.textContent = part;
      else {
        const [a, b, c] = part;
        if (a) s.append(`${a} `);
        s.append(el("b", null, b));
        if (c) s.append(` ${c}`);
      }
      p.append(s);
    }
  }

  function chip(label, n, on, act) {
    const b = el("button", "chip", label);
    b.type = "button";
    b.setAttribute("aria-pressed", String(on));
    if (n != null) b.append(el("span", "n", fmt(n)));
    if (n === 0 && !on) b.disabled = true;
    b.addEventListener("click", act);
    return b;
  }

  function renderDaysOrTape() {
    const box = $("days");
    box.replaceChildren();
    if (state.tab === "new" && DAYS.length) {
      box.hidden = false;
      const top = Math.max(1, ...DAYS.map((d) => d.count));
      const addDay = (val, big, small, pct) => {
        const b = el("button", "day");
        b.type = "button";
        b.setAttribute("aria-pressed", String(state.day === val));
        b.append(el("b", null, big), el("small", null, small));
        if (pct != null) { const bar = el("i"); bar.style.setProperty("--w", `${pct}%`); b.append(bar); }
        b.addEventListener("click", () => { state.day = val; render(); });
        box.append(b);
      };
      if (DAYS.length > 1) addDay("all", "全部", `${DAYS.length}期·${fmt(relItems.length)}`, null);
      for (const { day, count } of DAYS) {
        const d = dayInfo(day);
        addDay(day, d.md, `${d.near === "今天" || d.near === "昨天" ? d.near + "·" : ""}${count}件`, Math.round((count / top) * 100));
      }
    } else if (state.tab === "bodies") {
      box.hidden = false;
      for (const np of NECK_PRESETS) {
        const b = el("button", "day");
        b.type = "button";
        b.setAttribute("aria-pressed", String(state.bNeckPreset === np.id && !state.bNeckMin && !state.bNeckMax));
        b.append(el("b", null, np.label), el("small", null, np.sub));
        b.addEventListener("click", () => {
          state.bNeckPreset = state.bNeckPreset === np.id ? "all" : np.id;
          state.bNeckMin = "";
          state.bNeckMax = "";
          render();
        });
        box.append(b);
      }
    } else {
      box.hidden = true;
    }
  }

  function renderBriefStrip() {
    const box = $("brief-strip");
    if (!BRIEF || (state.tab !== "new" && state.tab !== "bodies")) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    box.replaceChildren();
    const st = BRIEF.stats || {};
    const isAi = BRIEF.mode === "ai";
    box.append(el("span", `brief-tag${isAi ? " ai" : ""}`, isAi ? "AI BJD 周报" : "本周 BJD 雷达"));

    const sum = el("div", "brief-summary");
    const addM = (num, lbl, cls, opt) => {
      const sp = el("span", opt ? "opt-sm" : "");
      if (sum.childElementCount) sp.append(el("span", "sep", "·"));
      sp.append(el("b", cls || "", fmt(num || 0)), ` ${lbl}`);
      sum.append(sp);
    };
    addM(st.releases_week || relItems.length, "新品");
    addM(st.bodies_total || bodyItems.length, "素体实测");
    addM(st.forums_total || FORUMS.length, "论坛热议", "", true);
    addM(st.events_active || 0, "活动截单", st.events_active ? "due" : "");
    if (st.psa_count) addM(st.psa_count, "社区预警", "due", true);
    box.append(sum);

    const jumps = el("div", "brief-jumps");
    const firstBodyRel = relItems.find((r) => r.cat === "body");
    if (firstBodyRel) {
      const a = el("a", "brief-jump");
      a.href = `#item=${encodeURIComponent(firstBodyRel.k)}`;
      a.append(el("b", null, "新素体"), say("span", null, firstBodyRel.name));
      a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openReleaseSheet(firstBodyRel, { push: true }); } });
      jumps.append(a);
    }
    const firstPsa = FORUMS.find((f) => (f.tags || []).includes("娃社预警"));
    if (firstPsa) {
      const a = el("a", "brief-jump");
      a.href = "#tab=forums";
      a.append(el("b", null, "预警"), say("span", null, firstPsa.zh || firstPsa.title));
      a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); state.fTag = "娃社预警"; switchTab("forums"); } });
      jumps.append(a);
    }
    if (jumps.childElementCount) box.append(jumps);

    const btn = el("button", "brief-open", "展开情报周报 →");
    btn.type = "button";
    btn.addEventListener("click", openBriefSheet);
    box.append(btn);
  }

  // ---- View 1: Releases (新品)
  function filteredReleases() {
    return relItems.filter((it) => {
      if (state.day !== "all" && it.day !== state.day) return false;
      if (state.cat !== "all" && it.cat !== state.cat) return false;
      for (const f of state.rFlags) if (!it.flagSet.has(f)) return false;
      if (state.rSrc.size && !it.srcs.some((s) => state.rSrc.has(s))) return false;
      if (state.rSize.size && !state.rSize.has(it.sc || "未标")) return false;
      if (state.rBrand.size && !state.rBrand.has(it.brand || "")) return false;
      for (const w of state.words) if (!it.hay.includes(w)) return false;
      return true;
    });
  }

  function releaseTile(it) {
    const li = el("li", "card");
    const a = el("a", "tile");
    a.href = `#item=${encodeURIComponent(it.k)}`;
    a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openReleaseSheet(it, { push: true, from: a }); } });
    const pic = makeShot(it);
    const tags = el("div", "tags");
    if (it.cat === "body") tags.append(el("span", "tag brand", "单售素体"));
    if (it.ev) tags.append(el("span", "tag soon", it.ev));
    else if (it.flagSet.has("stock")) tags.append(el("span", "tag", "现货"));
    else if (it.flagSet.has("ltd")) tags.append(el("span", "tag warn", "限定"));
    if (tags.childElementCount) pic.append(tags);

    const info = el("div", "info");
    const ey = el("p", "eyebrow");
    ey.append(say("span", null, [it.brand || SOURCES[it.srcs[0]] || it.srcs[0], it.dtype].filter(Boolean).join(" · ")));
    const right = [it.sc, it.h ? `${it.h}cm` : ""].filter(Boolean)[0] || "";
    if (right) ey.append(el("span", null, right));

    const when = el("p", "when");
    when.append(el("span", null, `${md(it.day)} · ${CATS[it.cat] || it.cat}`));
    if (it.left != null) when.append(el("span", `st ${it.left <= 3 ? "due" : it.left <= 7 ? "soon" : ""}`, leftText(it.left)));
    else if (it.flagSet.has("pre")) when.append(el("span", "st ok", "预订中"));

    info.append(ey, say("h3", "name", it.name), priceNode(it), when);
    a.append(pic, info);
    li.append(a, favBtn("release", it.k, isFavRel(it), () => toggleFavRel(it)));
    return li;
  }

  function releaseRow(it) {
    const li = el("li", "row");
    const a = el("a", "row-hit");
    a.href = `#item=${encodeURIComponent(it.k)}`;
    a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openReleaseSheet(it, { push: true, from: a }); } });
    const main = el("div", "row-main");
    main.append(
      el("p", "ctx", [it.brand || it.srcs[0], CATS[it.cat], it.ev].filter(Boolean).join(" · ")),
      say("h3", "name", it.name),
      el("p", "facts", [it.sc, it.yuan ? `≈¥${fmt(it.yuan)}` : "", it.left != null ? leftText(it.left) : md(it.day)].filter(Boolean).join(" · "))
    );
    const cell = (cls, top, sub) => {
      const c = el("div", `cell ${cls}`);
      c.append(el("span", null, top || "—"));
      if (sub) c.append(el("small", null, sub));
      return c;
    };
    a.append(
      makeShot(it, { small: true }),
      main,
      cell("", it.brand || "—", [it.sc, it.h ? `${it.h}cm` : ""].filter(Boolean).join(" · ")),
      cell("", it.dtype, it.mat),
      cell("num", it.yuan ? `≈¥${fmt(it.yuan)}` : "—", it.price && it.cur !== "CNY" ? `${fmt(it.price)} ${it.cur}` : ""),
      cell("", it.left != null ? leftText(it.left) : md(it.day), it.srcs.join("+"))
    );
    li.append(a, favBtn("release", it.k, isFavRel(it), () => toggleFavRel(it)));
    return li;
  }

  function renderReleasesView() {
    const list = filteredReleases();
    const h1 = $("headline");
    h1.textContent = state.day === "all" ? "BJD / MJD 新品情报" : dayInfo(state.day).long;
    const bodyCount = list.filter((x) => x.cat === "body").length;
    const evCount = list.filter((x) => x.ev || x.left != null).length;
    setFacts([
      ["共收录", fmt(list.length), "款新品"],
      bodyCount && ["含单售素体", fmt(bodyCount), "款"],
      evCount && ["折扣 / 截单", fmt(evCount), "项"],
      ["覆盖", fmt(Object.keys(SOURCES).length), "大全球渠道"],
    ]);

    // Chips
    const chips = $("chips");
    chips.replaceChildren();
    const basePool = relItems.filter((it) => (state.day === "all" || it.day === state.day) && state.words.every((w) => it.hay.includes(w)));
    chips.append(chip("全部", basePool.length, state.cat === "all", () => { state.cat = "all"; render(); }));
    for (const c of CAT_ORDER) {
      const n = basePool.filter((it) => it.cat === c).length;
      if (!n && state.cat !== c) continue;
      chips.append(chip(CATS[c], n, state.cat === c, () => { state.cat = state.cat === c ? "all" : c; render(); }));
    }
    chips.append(el("span", "rule"));
    for (const [fk, fl] of [["pre", "预订中"], ["event", "折扣活动"], ["stock", "现货"], ["ltd", "限定"]]) {
      const n = basePool.filter((it) => it.flagSet.has(fk)).length;
      if (!n && !state.rFlags.has(fk)) continue;
      chips.append(chip(fl, n, state.rFlags.has(fk), () => {
        if (state.rFlags.has(fk)) state.rFlags.delete(fk); else state.rFlags.add(fk);
        render();
      }));
    }

    // Sort (prefer photographed items first in default view, just like figure-news)
    const sorted = [...list];
    if (state.rSort === "price-desc") sorted.sort((a, b) => (b.yuan || -1) - (a.yuan || -1));
    else if (state.rSort === "price-asc") sorted.sort((a, b) => (a.yuan || 1e9) - (b.yuan || 1e9));
    else if (state.rSort === "due") sorted.sort((a, b) => (a.left == null ? 9999 : a.left) - (b.left == null ? 9999 : b.left));
    else sorted.sort((a, b) => Number(Boolean(b.img)) - Number(Boolean(a.img)) || (b.day || "").localeCompare(a.day || "") || (b.srcs.length - a.srcs.length));

    const secs = state.rSort === "auto"
      ? CAT_ORDER.map((c) => ({ title: CATS[c], items: sorted.filter((x) => x.cat === c) })).filter((s) => s.items.length)
      : [{ title: "", items: sorted }];

    renderSections(secs, (it) => (state.view === "list" ? releaseRow(it) : releaseTile(it)),
      [["", ""], ["新品名称", ""], ["品牌 · 尺寸", ""], ["体系 · 材质", ""], ["参考价", "num"], ["截单 / 收录", ""]]);
  }

  // ---- View 2: Bodies Atlas (素体库)
  function filteredBodies() {
    const preset = NECK_PRESETS.find((p) => p.id === state.bNeckPreset);
    const nMin = state.bNeckMin !== "" ? parseFloat(state.bNeckMin) : (preset && preset.min != null ? preset.min : null);
    const nMax = state.bNeckMax !== "" ? parseFloat(state.bNeckMax) : (preset && preset.max != null ? preset.max : null);

    return bodyItems.filter((b) => {
      if (state.bSize !== "all" && b.sc !== state.bSize) return false;
      if (state.bType !== "all" && b.type !== state.bType) return false;
      if (state.bGender !== "all" && b.gender !== state.bGender) return false;
      if (state.bPhotoOnly && !b.hasImg) return false;
      if (nMin != null && (b.neck == null || b.neck < nMin)) return false;
      if (nMax != null && (b.neck == null || b.neck > nMax)) return false;
      if (state.bReg.size && !state.bReg.has(b.reg)) return false;
      if (state.bAvail.size && !state.bAvail.has(b.avail || "未标")) return false;
      if (state.bBrand.size && !state.bBrand.has(b.brand)) return false;
      for (const st of state.bStyle) if (!(b.styles || []).includes(st)) return false;
      for (const w of state.words) if (!b.hay.includes(w)) return false;
      return true;
    });
  }

  function bodyTile(b) {
    const li = el("li", "card");
    const a = el("a", "tile");
    a.href = `#body=${encodeURIComponent(b.id)}`;
    a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openBodySheet(b, { push: true, from: a }); } });

    const pic = makeShot(b, { whole: true });
    const tags = el("div", "tags");
    tags.append(el("span", `tag${b.type === "MJD" ? " brand" : ""}`, b.type));
    if (b.avail === "停产预警" || b.avail === "已停产") tags.append(el("span", "tag warn", b.avail));
    else if (b.views && b.views.length > 1) tags.append(el("span", "tag", `${b.views.length}视角`));
    pic.append(tags);

    const cmp = el("button", "cmp-btn", compareIds.has(b.id) ? "✓ 已选对比" : "+ 对比");
    cmp.type = "button";
    cmp.dataset.bid = b.id;
    cmp.setAttribute("aria-pressed", String(compareIds.has(b.id)));
    cmp.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); toggleCompare(b.id); });
    pic.append(cmp);

    const sp = b.specs || {};
    const info = el("div", "info");
    const ey = el("p", "eyebrow");
    ey.append(
      say("span", null, `${b.brand_cn !== b.brand ? b.brand + " " + b.brand_cn : b.brand}`),
      el("span", null, [b.country, GENDER_LABEL[b.gender]].filter(Boolean).join(" · "))
    );
    const metrics = el("p", "body-metrics");
    if (b.h) metrics.append(el("span", null, "高 "), el("b", null, `${b.h}cm`));
    if (sp.neck_cm) metrics.append(el("span", null, "脖 "), el("b", null, `${sp.neck_cm}`));
    if (sp.chest_cm && sp.waist_cm && sp.hip_cm) metrics.append(el("span", null, `三围 ${sp.chest_cm}/${sp.waist_cm}/${sp.hip_cm}`));

    const when = el("p", "when");
    when.append(el("span", null, [b.mat, ...(b.styles || []).slice(0, 2)].filter(Boolean).join(" · ")));
    if (b.price_cny) when.append(el("span", "st", `≈¥${fmt(b.price_cny)}`));

    info.append(ey, say("h3", "name", b.name_cn || b.name), metrics, when);
    a.append(pic, info);
    li.append(a, favBtn("body", b.id, isFavBody(b), () => toggleFavBody(b)));
    return li;
  }

  function bodyRow(b) {
    const li = el("li", "row");
    const a = el("a", "row-hit");
    a.href = `#body=${encodeURIComponent(b.id)}`;
    a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openBodySheet(b, { push: true, from: a }); } });
    const sp = b.specs || {};
    const main = el("div", "row-main");
    main.append(
      el("p", "ctx", [b.brand, b.sc, b.type, GENDER_LABEL[b.gender]].filter(Boolean).join(" · ")),
      say("h3", "name", b.name_cn || b.name),
      el("p", "facts", [b.h && `高 ${b.h}cm`, sp.neck_cm && `脖围 ${sp.neck_cm}cm`, sp.chest_cm && `胸 ${sp.chest_cm}`].filter(Boolean).join(" · "))
    );
    const cell = (cls, top, sub) => {
      const c = el("div", `cell ${cls}`);
      c.append(el("span", null, top || "—"));
      if (sub) c.append(el("small", null, sub));
      return c;
    };
    a.append(
      makeShot(b, { small: true, whole: true }),
      main,
      cell("num", b.h ? `${b.h} cm` : "—", sp.height_no_head_cm ? `无头 ${sp.height_no_head_cm}` : ""),
      cell("num", sp.neck_cm ? `脖 ${sp.neck_cm}` : "—", sp.shoulder_cm ? `肩 ${sp.shoulder_cm}` : ""),
      cell("num", sp.chest_cm ? `${sp.chest_cm}/${sp.waist_cm || "-"}/${sp.hip_cm || "-"}` : "—", sp.foot_cm ? `脚 ${sp.foot_cm}cm` : ""),
      cell("num", b.price_cny ? `≈¥${fmt(b.price_cny)}` : "—", b.avail || "")
    );
    li.append(a, favBtn("body", b.id, isFavBody(b), () => toggleFavBody(b)));
    return li;
  }

  function renderBodiesView() {
    const list = filteredBodies();
    $("headline").textContent = "BJD / MJD 素体实测图鉴";
    const imgN = list.filter((b) => b.hasImg).length;
    const neckN = list.filter((b) => b.neck != null).length;
    setFacts([
      ["筛选命中", fmt(list.length), "款素体"],
      ["已测脖围", fmt(neckN), "款（顶部可一键按脖围速配）"],
      ["实拍图库", fmt(imgN), "款"],
      ["点击卡片「+ 对比」可 4 体并排比对"],
    ]);

    const chips = $("chips");
    chips.replaceChildren();
    chips.append(chip("全部尺寸", bodyItems.length, state.bSize === "all", () => { state.bSize = "all"; render(); }));
    for (const sc of SIZES) {
      const n = bodyItems.filter((b) => b.sc === sc).length;
      if (!n && state.bSize !== sc) continue;
      chips.append(chip(sc, n, state.bSize === sc, () => { state.bSize = state.bSize === sc ? "all" : sc; render(); }));
    }
    chips.append(el("span", "rule"));
    for (const [tp, lbl] of [["BJD", "树脂 BJD"], ["MJD", "胶皮 MJD"]]) {
      chips.append(chip(lbl, bodyItems.filter((b) => b.type === tp).length, state.bType === tp, () => {
        state.bType = state.bType === tp ? "all" : tp; render();
      }));
    }
    for (const [g, lbl] of [["male", "男体"], ["female", "女体"]]) {
      chips.append(chip(lbl, bodyItems.filter((b) => b.gender === g).length, state.bGender === g, () => {
        state.bGender = state.bGender === g ? "all" : g; render();
      }));
    }
    chips.append(chip("仅实拍图", bodyItems.filter((b) => b.hasImg).length, state.bPhotoOnly, () => {
      state.bPhotoOnly = !state.bPhotoOnly; render();
    }));

    const sorted = [...list];
    if (state.bSort === "h-desc") sorted.sort((a, b) => (b.h || 0) - (a.h || 0));
    else if (state.bSort === "h-asc") sorted.sort((a, b) => (a.h || 999) - (b.h || 999));
    else if (state.bSort === "neck-desc") sorted.sort((a, b) => (b.neck || 0) - (a.neck || 0));
    else if (state.bSort === "neck-asc") sorted.sort((a, b) => (a.neck || 999) - (b.neck || 999));
    else if (state.bSort === "price-asc") sorted.sort((a, b) => (a.price_cny || 99999) - (b.price_cny || 99999));
    else sorted.sort((a, b) => SIZES.indexOf(a.sc) - SIZES.indexOf(b.sc) || Number(b.hasImg) - Number(a.hasImg) || (b.h || 0) - (a.h || 0));

    const secs = state.bSort === "auto"
      ? SIZES.map((sc) => ({ title: sc, items: sorted.filter((x) => x.sc === sc) })).filter((s) => s.items.length)
      : [{ title: "", items: sorted }];

    renderSections(secs, (b) => (state.view === "list" ? bodyRow(b) : bodyTile(b)),
      [["", ""], ["素体型号 · 品牌", ""], ["身高 / 无头", "num"], ["脖围 / 肩宽", "num"], ["三围 / 脚长", "num"], ["参考价", "num"]]);
  }

  // ---- View 3: Global Forums Deep-Dive (论坛深挖)
  function renderForumsView() {
    $("headline").textContent = "全球 BJD 论坛深挖与情报";
    const okSrcs = Object.values(FORUMS_META.runs || {}).filter((r) => r.status === "ok").length;
    const psaN = FORUMS.filter((f) => (f.tags || []).includes("娃社预警")).length;
    setFacts([
      ["深挖收录", fmt(FORUMS.length), "篇讨论与情报"],
      ["监控社区", fmt(okSrcs), "处（英 / 法 / 俄 / 日）"],
      psaN && ["娃社预警", fmt(psaN), "条"],
      "涵盖 DollDreaming · Matériel Céleste · BJD-Club · DoA Wiki · Volks",
    ]);

    const matched = FORUMS.filter((f) => {
      if (!state.words.length) return true;
      const hay = [f.title, f.zh, f.summary, f.src_name, f.board, ...(f.tags || [])].filter(Boolean).join(" ").toLowerCase();
      return state.words.every((w) => hay.includes(w));
    });

    const chips = $("chips");
    chips.replaceChildren();
    chips.append(chip("全部来源", matched.length, state.fCat === "all" && !state.fTag, () => { state.fCat = "all"; state.fTag = ""; render(); }));
    for (const c of Object.keys(FORUM_CATS)) {
      const n = matched.filter((x) => x.cat === c && (!state.fTag || (x.tags || []).includes(state.fTag))).length;
      if (!n && state.fCat !== c) continue;
      chips.append(chip(FORUM_CATS[c], n, state.fCat === c, () => { state.fCat = state.fCat === c ? "all" : c; render(); }));
    }
    chips.append(el("span", "rule"));
    for (const tg of FORUM_TAGS) {
      const n = matched.filter((x) => (state.fCat === "all" || x.cat === state.fCat) && (x.tags || []).includes(tg)).length;
      if (!n && state.fTag !== tg) continue;
      chips.append(chip(tg, n, state.fTag === tg, () => { state.fTag = state.fTag === tg ? "" : tg; render(); }));
    }

    const list = matched.filter((x) => (state.fCat === "all" || x.cat === state.fCat) && (!state.fTag || (x.tags || []).includes(state.fTag)));
    const host = $("list");
    host.replaceChildren();
    queue = []; cursor = 0;

    const groups = new Map();
    for (const f of list) {
      const d = f.day || "近期";
      if (!groups.has(d)) groups.set(d, []);
      groups.get(d).push(f);
    }
    for (const [day, arr] of groups.entries()) {
      const sec = el("section", "sec");
      const h = el("h2", "sec-h");
      const lbl = /^\d{4}-\d{2}-\d{2}$/.test(day) ? `${dayInfo(day).long}（${dayInfo(day).near}）` : day;
      h.append(el("span", null, lbl), el("i", null, `${arr.length} 条`));
      sec.append(h);
      const ul = el("ul", "feed-list");
      for (const f of arr) {
        const li = el("li", "feed-row");
        const a = el("a", "news-hit");
        const href = safeUrl(f.url);
        if (href) { a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer"; }
        const main = el("div", "news-main");
        const meta = el("div", "news-meta");
        const srcWrap = el("span", "news-src");
        srcWrap.append(el("span", `news-dot cat-${f.cat || ""}`), f.src_name || f.src);
        meta.append(srcWrap);
        if (f.board && f.board !== f.src_name) meta.append(el("span", null, f.board));
        if (f.lang) meta.append(el("span", "lang-pill", f.lang));
        if (f.replies > 0) meta.append(el("span", "rep-pill", `${fmt(f.replies)} 回复`));
        for (const t of (f.tags || []).slice(0, 3)) {
          meta.append(el("span", `news-tag-txt${t === "娃社预警" ? " warn" : ""}`, `#${t}`));
        }
        main.append(meta);
        if (f.zh) main.append(el("h3", "news-title", f.zh), say("p", "news-orig", f.title));
        else main.append(say("h3", "news-title", f.title));
        if (f.summary) main.append(say("p", "news-desc", f.summary));
        a.append(main);
        const th = f.thumb || safeUrl(f.img);
        if (th) {
          const im = el("img", "news-thumb");
          im.alt = ""; im.loading = "lazy";
          if (/^https?:\/\//i.test(th)) im.referrerPolicy = "no-referrer";
          im.src = th;
          im.addEventListener("error", () => im.remove(), { once: true });
          a.append(im);
        }
        li.append(a);
        ul.append(li);
      }
      sec.append(ul);
      host.append(sec);
    }
    showEmpty(!list.length, FORUMS.length > 0, "没有符合条件的论坛帖", "换个关键词，或切换社区分类与话题标签。");
  }

  // ---- View 4: Company Events, Preorder Deadlines & Alerts (活动截单)
  const eventTone = (ev) => {
    if (ev.type === "forum_psa" || ev.type === "sold_out" || (ev.type === "closing_soon" && ev.severity === "high")) return "due";
    if (ev.type === "new_body") return "brand";
    if (ev.type === "price_drop" || ev.type === "restock") return "ok";
    return "soon";
  };

  function renderEventsView() {
    $("headline").textContent = "娃社折扣 · 截单与社区预警";
    const hiN = EVENTS.filter((e) => e.severity === "high").length;
    setFacts([
      ["监控记录", fmt(EVENTS.length), "条"],
      hiN && ["高优先级", fmt(hiN), "条"],
      "聚合 LegendDoll 活动倒计时 · 临期截单 · 新素体速报 · 论坛避雷预警",
    ]);

    const matched = EVENTS.filter((e) => {
      if (!state.words.length) return true;
      const hay = [e.name, e.maker, e.title, e.detail, EVENT_TYPES[e.type]].filter(Boolean).join(" ").toLowerCase();
      return state.words.every((w) => hay.includes(w));
    });

    const chips = $("chips");
    chips.replaceChildren();
    chips.append(chip("全部动态", matched.length, state.eType === "all", () => { state.eType = "all"; render(); }));
    for (const t of Object.keys(EVENT_TYPES)) {
      const n = matched.filter((x) => x.type === t).length;
      if (!n && state.eType !== t) continue;
      chips.append(chip(EVENT_TYPES[t], n, state.eType === t, () => { state.eType = state.eType === t ? "all" : t; render(); }));
    }

    const list = state.eType === "all" ? matched : matched.filter((x) => x.type === state.eType);
    const host = $("list");
    host.replaceChildren();
    queue = []; cursor = 0;

    if (list.length) {
      const sec = el("section", "sec");
      const ul = el("ul", "feed-list");
      for (const ev of list) {
        const li = el("li", "feed-row");
        const target = ev.k && relByKey.get(ev.k);
        const tone = eventTone(ev);
        const hasPic = Boolean((target && target.img) || ev.img);
        const a = el("a", `alert-hit tone-${tone}${hasPic ? "" : " no-img"}`);
        if (target) {
          a.href = `#item=${encodeURIComponent(target.k)}`;
          a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openReleaseSheet(target, { push: true, from: a }); } });
        } else if (safeUrl(ev.url)) {
          a.href = ev.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        }
        if (hasPic) a.append(makeShot(target || { img: ev.img }, { small: true }));
        const main = el("div", "alert-main");
        const meta = el("div", "alert-meta");
        meta.append(el("span", `alert-badge ${tone}`, EVENT_TYPES[ev.type] || ev.type));
        if (ev.maker) meta.append(say("span", null, ev.maker));
        if (ev.end_date) meta.append(el("span", null, `截止 ${ev.end_date}`));
        else if (ev.day) meta.append(el("span", null, md(ev.day)));
        const msg = el("p", "alert-msg");
        msg.append(el("b", null, ev.title));
        if (ev.detail && ev.detail !== ev.name) msg.append(` — ${ev.detail}`);
        main.append(meta, say("h3", "alert-name", ev.name), msg);
        a.append(main);
        li.append(a);
        ul.append(li);
      }
      sec.append(ul);
      host.append(sec);
    }
    showEmpty(!list.length, EVENTS.length > 0, "暂无符合条件的活动或预警", "切换分类或清空搜索词。");
  }

  // ---- View 5: Brands Encyclopedia (品牌图鉴)
  function renderBrandsView() {
    const entries = Object.entries(BRANDS).map(([key, b]) => {
      const reg = ["CN", "KR", "JP"].includes(b.country) ? b.country : "WEST";
      return {
        key, ...b, reg,
        count: brandBodyCounts.get(key) || 0,
        hay: [key, b.cn, b.country, b.focus, b.blurb, b.status_note, ...(b.scales || [])].filter(Boolean).join(" ").toLowerCase(),
      };
    });

    $("headline").textContent = "全球 BJD / MJD 品牌图鉴";
    const warnN = entries.filter((x) => x.status === "warn").length;
    setFacts([
      ["收录品牌", fmt(entries.length), "家（中 / 韩 / 日 / 欧美俄）"],
      warnN && ["风险预警品牌", fmt(warnN), "家"],
      "点击「查看素体」可直达该社全部实测身体档案",
    ]);

    const chips = $("chips");
    chips.replaceChildren();
    chips.append(chip("全部地区", entries.length, state.brReg === "all", () => { state.brReg = "all"; render(); }));
    for (const [rk, rl] of Object.entries(REGION_LABEL)) {
      chips.append(chip(rl, entries.filter((x) => x.reg === rk).length, state.brReg === rk, () => {
        state.brReg = state.brReg === rk ? "all" : rk; render();
      }));
    }
    chips.append(el("span", "rule"));
    for (const [sk, sm] of Object.entries(BRAND_STATUS)) {
      const n = entries.filter((x) => (x.status || "active") === sk).length;
      if (!n && state.brStatus !== sk) continue;
      chips.append(chip(sm.label, n, state.brStatus === sk, () => {
        state.brStatus = state.brStatus === sk ? "all" : sk; render();
      }));
    }

    const list = entries.filter((x) => {
      if (state.brReg !== "all" && x.reg !== state.brReg) return false;
      if (state.brStatus !== "all" && (x.status || "active") !== state.brStatus) return false;
      for (const w of state.words) if (!x.hay.includes(w)) return false;
      return true;
    }).sort((a, b) => (a.status === "warn" ? -1 : 0) - (b.status === "warn" ? -1 : 0) || b.count - a.count || a.key.localeCompare(b.key));

    const host = $("list");
    host.replaceChildren();
    queue = []; cursor = 0;

    if (list.length) {
      const sec = el("section", "sec");
      const ul = el("ul", "brand-grid");
      for (const b of list) {
        const li = el("li", `brand-card${b.status === "warn" ? " warn" : ""}`);
        const top = el("div", "brand-top");
        const h = el("h3", null, b.key);
        if (b.cn && b.cn !== b.key) h.append(el("small", null, b.cn));
        const stInfo = BRAND_STATUS[b.status || "active"] || BRAND_STATUS.active;
        top.append(h, el("span", `pill ${stInfo.cls}`, stInfo.label));

        const badges = el("div", "brand-badges");
        if (b.country) badges.append(el("span", "pill", b.country));
        if (b.focus) badges.append(el("span", "pill", b.focus));
        for (const sc of (b.scales || []).slice(0, 4)) badges.append(el("span", "pill", sc));

        li.append(top, badges, el("p", "brand-blurb", b.blurb || ""));
        if (b.status_note) li.append(el("p", "brand-warn-note", `⚠ ${b.status_note}`));

        if (b.rel && b.rel.length) {
          const rels = el("div", "brand-rels");
          rels.append(el("span", null, "关联体系："));
          for (const [other, note] of b.rel) {
            const btn = el("button", "chip", other);
            btn.type = "button";
            btn.title = note;
            btn.style.height = "22px";
            btn.style.fontSize = "11px";
            btn.addEventListener("click", () => {
              state.q = other.toLowerCase();
              state.words = [other.toLowerCase()];
              $("q").value = other;
              render();
            });
            rels.append(btn);
          }
          li.append(rels);
        }

        const foot = el("div", "brand-foot");
        if (b.count > 0) {
          const go = el("button", "btn", `查看 ${b.count} 款素体 →`);
          go.type = "button";
          go.style.height = "30px";
          go.style.fontSize = "12px";
          go.addEventListener("click", () => {
            resetBodyFilters();
            state.bBrand.add(b.key);
            switchTab("bodies");
          });
          foot.append(go);
        } else {
          foot.append(el("span", "st mute", "暂无收录单售素体"));
        }
        if (safeUrl(b.site)) {
          const a = el("a", "link", "官网 ↗");
          a.href = b.site; a.target = "_blank"; a.rel = "noopener noreferrer";
          foot.append(a);
        }
        li.append(foot);
        ul.append(li);
      }
      sec.append(ul);
      host.append(sec);
    }
    showEmpty(!list.length, true, "没有匹配的品牌", "清空关键词或切换地区筛选。");
  }

  // ---- View 6: Favourites (收藏)
  function renderFavView() {
    const savedBodies = Object.keys(favBody).map((id) => bodyById.get(id)).filter(Boolean);
    const savedRels = Object.keys(favRel).map((k) => relByKey.get(k) || { ...favRel[k], _kind: "release", offers: [], flagSet: new Set(), srcs: [] }).filter(Boolean);

    $("headline").textContent = "我的收藏夹";
    setFacts([
      ["收藏素体", fmt(savedBodies.length), "款"],
      ["收藏新品", fmt(savedRels.length), "件"],
      "仅保存在当前浏览器本地",
    ]);

    const chips = $("chips");
    chips.replaceChildren();
    if (savedBodies.length >= 2) {
      const btn = el("button", "btn accent", `将收藏的 ${Math.min(4, savedBodies.length)} 款素体加入并排对比`);
      btn.type = "button";
      btn.style.height = "28px";
      btn.style.fontSize = "12px";
      btn.addEventListener("click", () => {
        compareIds.clear();
        for (const b of savedBodies.slice(0, 4)) compareIds.add(b.id);
        saveCompare();
        openCompareSheet();
      });
      chips.append(btn);
    }

    const host = $("list");
    host.replaceChildren();
    queue = []; cursor = 0;

    if (savedBodies.length) {
      const sec = el("section", "sec");
      const h = el("h2", "sec-h");
      h.append(el("span", null, "收藏的素体"), el("i", null, `${savedBodies.length} 款`));
      sec.append(h);
      const ul = el("ul", "grid");
      for (const b of savedBodies) ul.append(bodyTile(b));
      sec.append(ul);
      host.append(sec);
    }
    if (savedRels.length) {
      const sec = el("section", "sec");
      const h = el("h2", "sec-h");
      h.append(el("span", null, "收藏的新品"), el("i", null, `${savedRels.length} 件`));
      sec.append(h);
      const ul = el("ul", "grid");
      for (const r of savedRels) ul.append(releaseTile(r));
      sec.append(ul);
      host.append(sec);
    }
    showEmpty(!savedBodies.length && !savedRels.length, false, "还没有收藏内容", "点击新品或素体右上角的心形图标，即可收藏到这里并随时发起并排对比。");
  }

  // ---- incremental section renderer
  let queue = [];
  let cursor = 0;
  let curHost = null;
  let curRenderItem = null;
  let curHeadCols = null;

  function openSec(sec) {
    const box = el("section", "sec");
    if (sec.title) {
      const h = el("h2", "sec-h");
      h.append(el("span", null, sec.title), el("i", null, `${sec.items.length} ${state.tab === "bodies" ? "款" : "件"}`));
      box.append(h);
    }
    const asRows = state.view === "list";
    const ul = el("ul", asRows ? "rows" : "grid");
    if (asRows && curHeadCols) {
      const hd = el("li", "rows-head");
      for (const [lbl, cls] of curHeadCols) hd.append(el("span", cls, lbl));
      ul.append(hd);
    }
    box.append(ul);
    $("list").append(box);
    return ul;
  }

  function pumpMore() {
    const end = Math.min(queue.length, cursor + 48);
    for (; cursor < end; cursor++) {
      const { sec, it, first } = queue[cursor];
      if (first) curHost = openSec(sec);
      curHost.append(curRenderItem(it));
    }
  }

  const sentinel = $("sentinel");
  const pager = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
    if (!entries.some((e) => e.isIntersecting) || cursor >= queue.length) return;
    pumpMore();
    pager.unobserve(sentinel);
    pager.observe(sentinel);
  }, { rootMargin: "900px 0px" }) : null;

  function renderSections(secs, renderItemFn, headCols) {
    $("list").replaceChildren();
    queue = [];
    cursor = 0;
    curHost = null;
    curRenderItem = renderItemFn;
    curHeadCols = headCols;
    for (const sec of secs) sec.items.forEach((it, i) => queue.push({ sec, it, first: i === 0 }));
    pumpMore();
    if (!pager) while (cursor < queue.length) pumpMore();
    else { pager.unobserve(sentinel); pager.observe(sentinel); }
    showEmpty(!queue.length, true, "没有符合条件的条目", "换个关键词，或点击下方清除筛选。");
  }

  function showEmpty(show, hasReset, title, text) {
    const empty = $("empty");
    empty.hidden = !show;
    if (show) {
      $("empty-title").textContent = title;
      $("empty-text").textContent = text;
      $("reset").hidden = !hasReset;
    }
  }

  // ---- active filter tokens
  function renderActiveTokens() {
    const box = $("active");
    box.replaceChildren();
    const add = (lbl, fn) => {
      const b = el("button", "token", lbl);
      b.type = "button";
      b.append(icon("close"));
      b.addEventListener("click", () => { fn(); render(); });
      box.append(b);
    };
    if (state.tab === "new") {
      for (const v of state.rSrc) add(`来源：${SOURCES[v] || v}`, () => state.rSrc.delete(v));
      for (const v of state.rSize) add(`尺寸：${v}`, () => state.rSize.delete(v));
      for (const v of state.rBrand) add(`品牌：${v}`, () => state.rBrand.delete(v));
    } else if (state.tab === "bodies") {
      if (state.bNeckMin || state.bNeckMax) add(`脖围：${state.bNeckMin || "0"}–${state.bNeckMax || "∞"}cm`, () => { state.bNeckMin = ""; state.bNeckMax = ""; });
      for (const v of state.bReg) add(REGION_LABEL[v] || v, () => state.bReg.delete(v));
      for (const v of state.bStyle) add(`风格：${v}`, () => state.bStyle.delete(v));
      for (const v of state.bAvail) add(`供货：${v}`, () => state.bAvail.delete(v));
      for (const v of state.bBrand) add(`品牌：${v}`, () => state.bBrand.delete(v));
    }
    const n = box.childElementCount;
    $("filter-count").hidden = !n;
    $("filter-count").textContent = String(n);
    if (n) {
      const clr = el("button", "link", "清除全部筛选");
      clr.type = "button";
      clr.addEventListener("click", () => { resetAllFilters(); render(); });
      box.append(clr);
    }
    box.hidden = !n;
  }

  function resetBodyFilters() {
    state.bSize = "all"; state.bType = "all"; state.bGender = "all"; state.bPhotoOnly = false;
    state.bNeckPreset = "all"; state.bNeckMin = ""; state.bNeckMax = "";
    state.bReg.clear(); state.bStyle.clear(); state.bAvail.clear(); state.bBrand.clear();
  }
  function resetAllFilters() {
    state.cat = "all"; state.rFlags.clear(); state.rSrc.clear(); state.rSize.clear(); state.rBrand.clear();
    resetBodyFilters();
    state.fCat = "all"; state.fTag = ""; state.eType = "all"; state.brReg = "all"; state.brStatus = "all";
    state.q = ""; state.words = []; $("q").value = "";
  }

  // ---- Detail Spec Sheet (Release & Body)
  let returnTo = null;
  const lock = (on) => document.documentElement.classList.toggle("locked", on);

  function kvBlock(title, rows) {
    const kept = rows.filter(([, v]) => v != null && v !== "" && (!Array.isArray(v) || v.length));
    if (!kept.length) return null;
    const sec = el("section", "block");
    sec.append(el("h3", null, title));
    const dl = el("dl", "kv");
    for (const [k, v] of kept) {
      dl.append(el("dt", null, k), el("dd", null, Array.isArray(v) ? v.join(" · ") : String(v)));
    }
    sec.append(dl);
    return sec;
  }

  function openReleaseSheet(it, opts) {
    const o = opts || {};
    const dlg = $("sheet");
    const at = queue.findIndex((e) => e.it && e.it._kind === "release" && e.it.k === it.k);
    const navBtn = (ic, lbl, target) => {
      const b = el("button", "icon-btn");
      b.type = "button"; b.setAttribute("aria-label", lbl); b.append(icon(ic));
      b.disabled = !target;
      if (target) b.addEventListener("click", () => openReleaseSheet(target.it, { swap: true }));
      return b;
    };
    const bar = el("div", "sheet-bar");
    const where = el("span", "where", `${it.srcs.map((s) => SOURCES[s] || s).join(" + ")} · ${md(it.day)} 收录`);
    const close = el("button", "icon-btn");
    close.type = "button"; close.setAttribute("aria-label", "关闭"); close.append(icon("close"));
    close.addEventListener("click", closeOverlay);
    bar.append(where, navBtn("prev", "上一件", at > 0 ? queue[at - 1] : null), navBtn("next", "下一件", at >= 0 && at + 1 < queue.length ? queue[at + 1] : null), favBtn("release", it.k, isFavRel(it), () => toggleFavRel(it)), close);
    dlg.dataset.kind = "release";
    dlg.dataset.key = it.k;

    const grid = el("div", "sheet-grid");
    const pic = el("div", "sheet-pic");
    const mainShot = makeShot(it, { eager: true, whole: true });
    pic.append(mainShot);
    const mainImg = mainShot.querySelector("img");
    const gal = (it.gal || []).map(safeUrl).filter(Boolean);
    if (gal.length) {
      const mbar = el("div", "pic-meta");
      const cnt = el("span", null, gal.length > 1 ? `官图 1 / ${gal.length}` : "官方产品图");
      const orig = el("a", null, "查看原图 ↗");
      orig.href = gal[0]; orig.target = "_blank"; orig.rel = "noopener noreferrer";
      mbar.append(cnt, orig);
      pic.append(mbar);
      if (gal.length > 1 && mainImg) {
        const strip = el("div", "gal");
        const btns = [];
        gal.forEach((u, i) => {
          const b = el("button", "gal-btn");
          b.type = "button";
          b.setAttribute("aria-pressed", String(i === 0));
          const im = el("img"); im.alt = ""; im.loading = "lazy"; im.referrerPolicy = "no-referrer";
          im.src = i === 0 && it.img ? it.img : u;
          im.addEventListener("error", () => b.remove(), { once: true });
          b.addEventListener("click", () => {
            mainImg.src = i === 0 && it.img ? it.img : u;
            orig.href = u;
            cnt.textContent = `官图 ${i + 1} / ${gal.length}`;
            btns.forEach((x, j) => x.setAttribute("aria-pressed", String(j === i)));
          });
          b.append(im); btns.push(b); strip.append(b);
        });
        pic.append(strip);
      }
    }

    const main = el("div", "sheet-main");
    const head = el("div", "sheet-head");
    if (it.brand) head.append(el("p", "ctx", `${it.brand} · ${CATS[it.cat] || it.cat}`));
    const h = say("h2", null, it.name); h.id = "sheet-title";
    head.append(h);
    if (it.alt) head.append(say("p", "alt", it.alt));
    const pills = el("div", "pills");
    pills.append(el("span", "pill brand", it.dtype || "BJD"));
    if (it.mat) pills.append(el("span", "pill", it.mat));
    if (it.sc) pills.append(el("span", "pill", it.sc));
    if (it.ev) pills.append(el("span", "pill soon", it.ev));
    if (it.flagSet.has("stock")) pills.append(el("span", "pill ok", "现货"));
    if (it.flagSet.has("ltd")) pills.append(el("span", "pill due", "限定"));
    head.append(pills);
    main.append(head);

    if (bInfo.status === "warn" && bInfo.status_note) {
      main.append(el("p", "brand-warn-note", `⚠ 品牌社区预警（${b.brand}）：${bInfo.status_note}`));
    }

    // 2x2 Matrix
    const biz = el("div", "biz-grid");
    const addB = (lbl, val, sub, cls) => {
      const c = el("div", "biz-cell");
      c.append(el("small", null, lbl), el("b", cls || "", val));
      if (sub) c.append(el("span", null, sub));
      biz.append(c);
    };
    addB("体系与材质", `${it.dtype} · ${it.mat}`, CATS[it.cat] || "");
    addB("尺寸与身高", it.sc || "未标尺寸", it.h ? `标称身高约 ${it.h} cm` : "详见源页面参数");
    addB("订货与截单", it.left != null ? leftText(it.left) : (it.flagSet.has("stock") ? "现货可购" : "预订/情报"),
      it.pe ? `截单日 ${it.pe}` : (it.ev || "以官方/代理公告为准"),
      it.left != null && it.left <= 3 ? "due" : it.flagSet.has("pre") ? "ok" : "");
    addB("参考价格", it.yuan ? `≈¥${fmt(it.yuan)}` : "价格未定",
      it.price && it.cur !== "CNY" ? `${fmt(it.price)} ${UNIT[it.cur] || it.cur}` : "以源页面实时价格为准");
    const secBiz = el("section", "block");
    secBiz.append(el("h3", null, "新品核心节点"), biz);
    main.append(secBiz);

    // Offers
    const offs = el("div", "offers");
    for (const off of (it.offers || [])) {
      const row = el("div", "offer");
      const who = el("div", "offer-who");
      who.append(el("p", "who", SOURCES[off.s] || off.s));
      const notes = [...(off.st || []), off.ev, off.pe && `截单 ${off.pe}`].filter(Boolean);
      if (notes.length) who.append(el("p", "note", notes.join(" · ")));
      const pBox = el("div", "price");
      if (off.cny != null) {
        pBox.append(el("b", null, `≈¥${fmt(off.cny)}`), el("span", "orig", `${fmt(off.price)} ${UNIT[off.cur] || off.cur}`));
      } else if (off.price != null) {
        pBox.append(el("b", null, off.cur === "CNY" ? `¥${fmt(off.price)}` : `${fmt(off.price)} ${UNIT[off.cur] || off.cur}`));
      } else {
        pBox.append(el("span", "na", "见原页"));
      }
      row.append(who, pBox);
      if (safeUrl(off.url)) {
        const lk = el("a", "btn", "前往原页");
        lk.href = off.url; lk.target = "_blank"; lk.rel = "noopener noreferrer";
        lk.append(icon("out"));
        row.append(lk);
      }
      offs.append(row);
    }
    const secOff = el("section", "block");
    secOff.append(el("h3", null, "收录来源与直达"), offs);
    main.append(secOff);

    if (it.specs && Object.keys(it.specs).length) {
      const sp = it.specs;
      const kv = kvBlock("页面解析围度参数", [
        ["身高", sp.height_cm && `${sp.height_cm} cm`],
        ["脖围", sp.neck_cm && `${sp.neck_cm} cm`],
        ["肩宽", sp.shoulder_cm && `${sp.shoulder_cm} cm`],
        ["胸 / 腰 / 臀", sp.chest_cm && `${sp.chest_cm} / ${sp.waist_cm || "-"} / ${sp.hip_cm || "-"} cm`],
        ["脚长", sp.foot_cm && `${sp.foot_cm} cm`],
      ]);
      if (kv) main.append(kv);
    }
    if (it.sum) {
      const bSum = el("section", "block");
      bSum.append(el("h3", null, "原文摘录"), el("p", "brief-overview", it.sum));
      main.append(bSum);
    }
    if (it.hot) {
      const st = el("div", "stats");
      for (const [l, v] of [["关注", it.hot.f], ["想买", it.hot.w], ["预订", it.hot.p], ["已入", it.hot.o]]) {
        const c = el("div", "stat");
        c.append(el("b", null, fmt(v || 0)), el("span", null, l));
        st.append(c);
      }
      const bHot = el("section", "block");
      bHot.append(el("h3", null, "HPOI 社区热度"), st);
      main.append(bHot);
    }

    grid.append(pic, main);
    const body = el("div", "sheet-body");
    body.append(grid);
    dlg.replaceChildren(bar, body);
    openModal(dlg, o.push ? `#item=${encodeURIComponent(it.k)}` : (o.swap ? { replace: `#item=${encodeURIComponent(it.k)}` } : null), o.from);
  }

  function openBodySheet(b, opts) {
    const o = opts || {};
    const dlg = $("sheet");
    const sp = b.specs || {};
    const bInfo = BRANDS[b.brand] || {};
    const at = queue.findIndex((e) => e.it && e.it._kind === "body" && e.it.id === b.id);
    const navBtn = (ic, lbl, target) => {
      const btn = el("button", "icon-btn");
      btn.type = "button"; btn.setAttribute("aria-label", lbl); btn.append(icon(ic));
      btn.disabled = !target;
      if (target) btn.addEventListener("click", () => openBodySheet(target.it, { swap: true }));
      return btn;
    };

    const bar = el("div", "sheet-bar");
    const where = el("span", "where");
    where.append(el("b", null, b.brand), ` · ${b.sc} · ${b.type}`);
    const cmpBtn = el("button", "btn", compareIds.has(b.id) ? "✓ 已在对比" : "+ 加入对比");
    cmpBtn.type = "button"; cmpBtn.style.height = "30px"; cmpBtn.style.fontSize = "12px";
    cmpBtn.addEventListener("click", () => {
      toggleCompare(b.id);
      cmpBtn.textContent = compareIds.has(b.id) ? "✓ 已在对比" : "+ 加入对比";
    });
    const close = el("button", "icon-btn");
    close.type = "button"; close.setAttribute("aria-label", "关闭"); close.append(icon("close"));
    close.addEventListener("click", closeOverlay);
    bar.append(where, navBtn("prev", "上一款", at > 0 ? queue[at - 1] : null), navBtn("next", "下一款", at >= 0 && at + 1 < queue.length ? queue[at + 1] : null), cmpBtn, favBtn("body", b.id, isFavBody(b), () => toggleFavBody(b)), close);
    dlg.dataset.kind = "body";
    dlg.dataset.key = b.id;

    const grid = el("div", "sheet-grid");
    const pic = el("div", "sheet-pic");
    const mainShot = makeShot(b, { eager: true, whole: true });
    pic.append(mainShot);
    const mainImg = mainShot.querySelector("img");
    const views = b.views || [];
    if (views.length) {
      const mbar = el("div", "pic-meta");
      const cnt = el("span", null, `${views[0].view} · ${views[0].part} (1/${views.length})`);
      const orig = el("a", null, "查看高清大图 ↗");
      orig.href = views[0].orig || views[0].thumb; orig.target = "_blank"; orig.rel = "noopener noreferrer";
      mbar.append(cnt, orig);
      pic.append(mbar);
      if (views.length > 1 && mainImg) {
        const strip = el("div", "gal");
        const btns = [];
        views.forEach((v, i) => {
          const btn = el("button", "gal-btn");
          btn.type = "button";
          btn.setAttribute("aria-pressed", String(i === 0));
          const im = el("img"); im.alt = ""; im.loading = "lazy"; im.src = v.thumb;
          btn.addEventListener("click", () => {
            mainImg.src = v.thumb;
            orig.href = v.orig || v.thumb;
            cnt.textContent = `${v.view} · ${v.part} (${i + 1}/${views.length})`;
            btns.forEach((x, j) => x.setAttribute("aria-pressed", String(j === i)));
          });
          btn.append(im); btns.push(btn); strip.append(btn);
        });
        pic.append(strip);
      }
    }

    const main = el("div", "sheet-main");
    const head = el("div", "sheet-head");
    head.append(el("p", "ctx", [b.brand, b.brand_cn !== b.brand ? b.brand_cn : "", b.country, b.scale].filter(Boolean).join(" · ")));
    const h = say("h2", null, b.name_cn || b.name); h.id = "sheet-title";
    head.append(h);
    if (b.name && b.name !== b.name_cn) head.append(el("p", "alt", b.name));
    const pills = el("div", "pills");
    pills.append(el("span", "pill brand", `${b.type} · ${b.mat}`));
    pills.append(el("span", "pill", GENDER_LABEL[b.gender] || b.gender));
    if (b.avail) pills.append(el("span", `pill ${b.avail.includes("停") ? "due" : b.avail === "常驻单售" ? "ok" : "soon"}`, b.avail));
    for (const s of (b.styles || [])) pills.append(el("span", "pill", s));
    head.append(pills);
    main.append(head);

    if (bInfo.status === "warn" && bInfo.status_note) {
      main.append(el("p", "brand-warn-note", `⚠ 品牌社区预警（${b.brand}）：${bInfo.status_note}`));
    }

    // 10-point Precision Anthropometric Strip
    const anthroData = [
      ["含头身高", b.h ? `${b.h} cm` : "—", false],
      ["无头身高", sp.height_no_head_cm ? `${sp.height_no_head_cm} cm` : "—", false],
      ["脖围 (配头)", sp.neck_cm ? `${sp.neck_cm} cm` : "—", true],
      ["肩宽", sp.shoulder_cm ? `${sp.shoulder_cm} cm` : "—", false],
      ["胸围", sp.chest_cm ? `${sp.chest_cm} cm` : "—", false],
      ["腰围", sp.waist_cm ? `${sp.waist_cm} cm` : "—", false],
      ["臀围", sp.hip_cm ? `${sp.hip_cm} cm` : "—", false],
      ["臂长", sp.arm_cm ? `${sp.arm_cm} cm` : "—", false],
      ["腿长", sp.leg_cm ? `${sp.leg_cm} cm` : "—", false],
      ["脚长", sp.foot_cm ? `${sp.foot_cm} cm` : "—", false],
    ];
    const anthro = el("div", "anthro-grid");
    for (const [lbl, val, isKey] of anthroData) {
      const c = el("div", `anthro-cell${isKey ? " key" : ""}`);
      c.append(el("small", null, lbl), el("b", null, val));
      anthro.append(c);
    }
    const secA = el("section", "block");
    secA.append(el("h3", null, "实测人体比例参数（厘米 cm）"), anthro);
    main.append(secA);

    if (b.hybrid) {
      const secH = el("section", "block");
      secH.append(el("h3", null, "配头与混搭手记"), el("div", "hybrid-box", b.hybrid));
      main.append(secH);
    }

    const kv = kvBlock("结构 · 肤色与配置", [
      ["参考单价", b.price_cny ? `≈¥${fmt(b.price_cny)}${b.price_usd ? ` ($${b.price_usd})` : ""}` : "详见官方/代理"],
      ["供货状态", b.avail],
      ["关节结构", sp.joint],
      ["适配头围", sp.head_fit_cm && `${sp.head_fit_cm} cm`],
      ["推荐眼珠", sp.eye_mm && `${sp.eye_mm} mm`],
      ["胸型选配", b.bust],
      ["常见肤色", sp.skins],
      ["补充备注", b.notes],
    ]);
    if (kv) main.append(kv);

    // Brand card & source actions
    const actRow = el("div", "pills");
    if (b.source && safeUrl(b.source.url)) {
      const a = el("a", "btn solid", `${b.source.site || "官方/代理来源"} ↗`);
      a.href = b.source.url; a.target = "_blank"; a.rel = "noopener noreferrer";
      actRow.append(a);
    }
    if (bInfo.site && safeUrl(bInfo.site)) {
      const a = el("a", "btn", `${b.brand} 官网 ↗`);
      a.href = bInfo.site; a.target = "_blank"; a.rel = "noopener noreferrer";
      actRow.append(a);
    }
    const matchBtn = el("button", "btn", "找相近脖围素体");
    matchBtn.type = "button";
    if (b.neck) {
      matchBtn.addEventListener("click", () => {
        hideOverlays();
        resetBodyFilters();
        state.bNeckMin = String(Math.max(1, +(b.neck - 0.6).toFixed(1)));
        state.bNeckMax = String(+(b.neck + 0.6).toFixed(1));
        switchTab("bodies");
        render();
        toast(`已筛选脖围 ${state.bNeckMin}–${state.bNeckMax} cm 的近似素体`);
      });
      actRow.append(matchBtn);
    }
    if (actRow.childElementCount) main.append(actRow);

    grid.append(pic, main);
    const body = el("div", "sheet-body");
    body.append(grid);
    dlg.replaceChildren(bar, body);
    openModal(dlg, o.push ? `#body=${encodeURIComponent(b.id)}` : (o.swap ? { replace: `#body=${encodeURIComponent(b.id)}` } : null), o.from);
  }

  // ---- Weekly BJD Radar Magazine Modal
  function openBriefSheet() {
    if (!BRIEF) return;
    const dlg = $("brief-sheet");
    const st = BRIEF.stats || {};
    const bar = el("div", "sheet-bar");
    const where = el("span", "where");
    const t = el("b", null, BRIEF.mode === "ai" ? "AI BJD 每周深度情报" : "本周 BJD 雷达周报");
    t.id = "brief-sheet-title";
    where.append(t, BRIEF.range ? ` · ${BRIEF.range}` : "");
    const close = el("button", "icon-btn");
    close.type = "button"; close.setAttribute("aria-label", "关闭"); close.append(icon("close"));
    close.addEventListener("click", closeOverlay);
    bar.append(where, close);

    const body = el("div", "sheet-body brief-body");
    const kpis = el("div", "brief-kpis");
    const addK = (lbl, num, cls, fn) => {
      const b = el("button", `brief-kpi ${cls}`);
      b.type = "button";
      b.append(el("small", null, lbl), el("b", null, fmt(num || 0)));
      b.addEventListener("click", () => { hideOverlays(); fn(); });
      kpis.append(b);
    };
    addK("近期新品", st.releases_week || relItems.length, "", () => switchTab("new"));
    addK("实测素体库", st.bodies_total || bodyItems.length, "ok", () => switchTab("bodies"));
    addK("论坛深挖", st.forums_total || FORUMS.length, "", () => switchTab("forums"));
    addK("活动/截单", st.events_active || 0, "soon", () => switchTab("events"));
    addK("社区预警", st.psa_count || 0, st.psa_count ? "due" : "", () => { state.fTag = "娃社预警"; switchTab("forums"); });
    body.append(kpis);

    if (BRIEF.overview) body.append(el("p", "brief-overview", BRIEF.overview));

    if ((BRIEF.highlights || []).length) {
      const sec = el("div", "brief-sec");
      sec.append(el("h3", "brief-col-h", "本周精选重点新品与新素体"));
      const grid = el("div", "brief-hl-grid");
      for (const h of BRIEF.highlights.slice(0, 5)) {
        const target = relByKey.get(h.k);
        const btn = el("button", "brief-hl");
        btn.type = "button";
        const pic = makeShot(target || {}, { eager: true });
        if (h.badge) pic.append(el("span", `brief-hl-tag ${h.tone || ""}`, h.badge));
        const info = el("div", "brief-hl-info");
        info.append(
          say("span", "brief-hl-name", h.title),
          el("span", "brief-hl-meta", [h.brand, h.size, h.price].filter(Boolean).join(" · "))
        );
        btn.append(pic, info);
        btn.addEventListener("click", () => { if (target) openReleaseSheet(target, { push: true }); });
        grid.append(btn);
      }
      sec.append(grid);
      body.append(sec);
    }

    const cols = el("div", "brief-grid");
    if ((BRIEF.forum_picks || []).length) {
      const c1 = el("div");
      const h = el("h3", "brief-col-h");
      h.append(el("span", null, "全球论坛高热深挖"), (() => {
        const b = el("button", null, "全部论坛 →"); b.type = "button";
        b.addEventListener("click", () => { hideOverlays(); switchTab("forums"); }); return b;
      })());
      c1.append(h);
      const ul = el("ul", "brief-list");
      for (const fp of BRIEF.forum_picks.slice(0, 4)) {
        const li = el("li");
        const a = el("a", "brief-card");
        if (safeUrl(fp.url)) { a.href = fp.url; a.target = "_blank"; a.rel = "noopener noreferrer"; }
        const top = el("div", "brief-card-top");
        top.append(el("span", "news-src", fp.src));
        if (fp.lang) top.append(el("span", "lang-pill", fp.lang));
        if (fp.replies) top.append(el("span", "rep-pill", `${fp.replies} 回复`));
        a.append(top, el("span", "brief-card-title", fp.title));
        if (fp.orig) a.append(el("span", "brief-card-sub", fp.orig));
        li.append(a); ul.append(li);
      }
      c1.append(ul); cols.append(c1);
    }
    if ((BRIEF.alerts || []).length) {
      const c2 = el("div");
      const h = el("h3", "brief-col-h");
      h.append(el("span", null, "娃社折扣 · 截单与预警"), (() => {
        const b = el("button", null, "全部活动 →"); b.type = "button";
        b.addEventListener("click", () => { hideOverlays(); switchTab("events"); }); return b;
      })());
      c2.append(h);
      const ul = el("ul", "brief-list");
      for (const ev of BRIEF.alerts.slice(0, 4)) {
        const li = el("li");
        const a = el("a", "brief-card");
        const target = ev.k && relByKey.get(ev.k);
        if (target) {
          a.href = `#item=${encodeURIComponent(target.k)}`;
          a.addEventListener("click", (e) => { if (plainClick(e)) { e.preventDefault(); openReleaseSheet(target, { push: true }); } });
        } else if (safeUrl(ev.url)) { a.href = ev.url; a.target = "_blank"; a.rel = "noopener noreferrer"; }
        const top = el("div", "brief-card-top");
        top.append(el("span", `alert-badge ${eventTone(ev)}`, EVENT_TYPES[ev.type] || ev.type));
        if (ev.maker) top.append(el("span", null, ev.maker));
        a.append(top, el("span", "brief-card-title", ev.name), el("span", "brief-card-sub", ev.title));
        li.append(a); ul.append(li);
      }
      c2.append(ul); cols.append(c2);
    }
    if (cols.childElementCount) body.append(cols);

    dlg.replaceChildren(bar, body);
    openModal(dlg);
  }

  // ---- Body Comparison Dock & 4-Body Silhouette Studio Modal
  function renderCompareDock() {
    const dock = $("compare-dock");
    if (!compareIds.size) { dock.hidden = true; return; }
    dock.hidden = false;
    dock.replaceChildren();
    const pills = el("div", "compare-dock-pills");
    for (const id of compareIds) {
      const b = bodyById.get(id);
      if (!b) continue;
      const p = el("span", "compare-dock-pill");
      p.append(`${b.brand} ${b.h ? b.h + "cm" : ""}`);
      const rm = el("button", null, "×");
      rm.type = "button";
      rm.addEventListener("click", () => { compareIds.delete(id); saveCompare(); });
      p.append(rm);
      pills.append(p);
    }
    const go = el("button", "dock-go", `开始并排对比 (${compareIds.size}/4)`);
    go.type = "button";
    go.addEventListener("click", openCompareSheet);
    const clr = el("button", "dock-clear", "清空");
    clr.type = "button";
    clr.addEventListener("click", () => { compareIds.clear(); saveCompare(); });
    dock.append(pills, go, clr);
  }

  function openCompareSheet() {
    const list = [...compareIds].map((id) => bodyById.get(id)).filter(Boolean);
    if (!list.length) return;
    const dlg = $("compare-sheet");
    const bar = el("div", "sheet-bar");
    const where = el("span", "where");
    const t = el("b", null, `素体 1:1 比例轮廓与实测参数并排对比（${list.length} 款）`);
    t.id = "compare-sheet-title";
    where.append(t);
    const close = el("button", "icon-btn");
    close.type = "button"; close.setAttribute("aria-label", "关闭"); close.append(icon("close"));
    close.addEventListener("click", closeOverlay);
    bar.append(where, close);

    const body = el("div", "sheet-body");

    // 1. Visual 1:1 Proportional Height Silhouette Stage
    const maxH = Math.max(40, ...list.map((b) => b.h || 40));
    const stage = el("div", "sil-stage");
    for (const b of list) {
      const col = el("div", "sil-col");
      const bWrap = el("div", "sil-bar-wrap");
      const px = b.h ? Math.max(36, Math.round((b.h / maxH) * 204)) : 90;
      const fig = el("div", "sil-fig");
      fig.style.height = `${px}px`;
      if (b.img) {
        const im = el("img"); im.src = b.img; im.alt = "";
        fig.append(im);
      } else {
        fig.style.background = "var(--sunken)";
      }
      fig.append(el("span", "sil-h-tag", b.h ? `${b.h}cm` : b.sc));
      bWrap.append(fig);
      const lbl = el("div", "sil-label");
      lbl.append(b.name_cn || b.name, el("small", null, `${b.brand} · ${b.type}`));
      col.append(bWrap, lbl);
      stage.append(col);
    }
    body.append(stage);

    // 2. Precision Anthropometric Diff Matrix Table
    const rows = [
      ["品牌 / 产地", (b) => `${b.brand} (${b.country || "—"})`, false],
      ["体系 / 材质", (b) => `${b.type} · ${b.mat}`, false],
      ["含头身高", (b) => b.h, true, "cm"],
      ["无头身高", (b) => b.specs.height_no_head_cm, true, "cm"],
      ["脖围 (配头)", (b) => b.specs.neck_cm, true, "cm"],
      ["肩宽", (b) => b.specs.shoulder_cm, true, "cm"],
      ["胸围", (b) => b.specs.chest_cm, true, "cm"],
      ["腰围", (b) => b.specs.waist_cm, true, "cm"],
      ["臀围", (b) => b.specs.hip_cm, true, "cm"],
      ["臂长", (b) => b.specs.arm_cm, true, "cm"],
      ["腿长", (b) => b.specs.leg_cm, true, "cm"],
      ["脚长", (b) => b.specs.foot_cm, true, "cm"],
      ["适配头围", (b) => b.specs.head_fit_cm ? `${b.specs.head_fit_cm} cm` : "—", false],
      ["推荐眼珠", (b) => b.specs.eye_mm ? `${b.specs.eye_mm} mm` : "—", false],
      ["参考单价", (b) => b.price_cny ? `≈¥${fmt(b.price_cny)}` : "—", false],
      ["供货状态", (b) => b.avail || "—", false],
      ["关节结构", (b) => b.specs.joint || "—", false],
      ["混搭手记", (b) => b.hybrid || b.notes || "—", false],
    ];
    const wrap = el("div", "cmp-tbl-wrap");
    const tbl = el("table", "cmp-tbl");
    const thead = el("thead");
    const htr = el("tr");
    htr.append(el("th", null, "对比维度"));
    for (const b of list) htr.append(el("th", null, `${b.brand} · ${b.sc}`));
    thead.append(htr);
    tbl.append(thead);
    const tbody = el("tbody");
    for (const [lbl, getter, isNum, unit] of rows) {
      const tr = el("tr");
      tr.append(el("th", null, lbl));
      const vals = list.map(getter);
      const nums = isNum ? vals.filter((v) => typeof v === "number") : [];
      const maxV = nums.length >= 2 ? Math.max(...nums) : null;
      vals.forEach((v) => {
        const td = el("td", isNum ? "num" : "");
        if (isNum) {
          td.textContent = typeof v === "number" ? `${v} ${unit || ""}` : "—";
          if (maxV != null && v === maxV && new Set(nums).size > 1) td.classList.add("hi");
        } else {
          td.textContent = v || "—";
        }
        tr.append(td);
      });
      tbody.append(tr);
    }
    tbl.append(tbody);
    wrap.append(tbl);
    body.append(wrap);

    dlg.replaceChildren(bar, body);
    openModal(dlg);
  }

  // ---- Filter Drawer
  function renderFilterPanel() {
    const dlg = $("filters");
    if (!dlg.open) return;
    const bar = el("div", "panel-bar");
    const title = el("h2", null, state.tab === "bodies" ? "素体高级筛选与脖围速配" : "新品高级筛选");
    title.id = "filters-title";
    const close = el("button", "icon-btn");
    close.type = "button"; close.setAttribute("aria-label", "关闭"); close.append(icon("close"));
    close.addEventListener("click", closeOverlay);
    bar.append(title, close);

    const body = el("div", "panel-body");
    const addGrp = (heading, hint, nodes) => {
      if (!nodes.length) return;
      const g = el("div", "group");
      const h = el("h3", null, heading);
      if (hint) h.append(el("small", null, hint));
      const opts = el("div", "opts");
      opts.append(...nodes);
      g.append(h, opts);
      body.append(g);
    };

    if (state.tab === "bodies") {
      // Exact neck range inputs
      const ng = el("div", "group");
      const nh = el("h3", null, "精准脖围区间（cm）");
      nh.append(el("small", null, "配头核心参数"));
      const rr = el("div", "range-row");
      const iMin = el("input"); iMin.type = "number"; iMin.step = "0.1"; iMin.placeholder = "最小 e.g. 9.0"; iMin.value = state.bNeckMin;
      const iMax = el("input"); iMax.type = "number"; iMax.step = "0.1"; iMax.placeholder = "最大 e.g. 11.5"; iMax.value = state.bNeckMax;
      const onRange = () => { state.bNeckPreset = "all"; state.bNeckMin = iMin.value; state.bNeckMax = iMax.value; render(); };
      iMin.addEventListener("input", onRange);
      iMax.addEventListener("input", onRange);
      rr.append(iMin, el("span", null, "至"), iMax, el("span", null, "cm"));
      ng.append(nh, rr);
      body.append(ng);

      addGrp("产地 / 地区", "", Object.entries(REGION_LABEL).map(([k, l]) =>
        chip(l, bodyItems.filter((b) => b.reg === k).length, state.bReg.has(k), () => {
          if (state.bReg.has(k)) state.bReg.delete(k); else state.bReg.add(k); render();
        })
      ));
      const styles = [...new Set(bodyItems.flatMap((b) => b.styles || []))];
      addGrp("体型风格标签", "可多选交集", styles.map((st) =>
        chip(st, bodyItems.filter((b) => (b.styles || []).includes(st)).length, state.bStyle.has(st), () => {
          if (state.bStyle.has(st)) state.bStyle.delete(st); else state.bStyle.add(st); render();
        })
      ));
      const avails = ["常驻单售", "限时受注", "仅随全套", "停产预警", "已停产"];
      addGrp("单售与供货状态", "", avails.map((av) =>
        chip(av, bodyItems.filter((b) => b.avail === av).length, state.bAvail.has(av), () => {
          if (state.bAvail.has(av)) state.bAvail.delete(av); else state.bAvail.add(av); render();
        })
      ));
      const topBrands = [...brandBodyCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 24);
      addGrp("主要品牌", "前 24 家", topBrands.map(([br, cnt]) =>
        chip(br, cnt, state.bBrand.has(br), () => {
          if (state.bBrand.has(br)) state.bBrand.delete(br); else state.bBrand.add(br); render();
        })
      ));
    } else {
      addGrp("情报来源", "", Object.keys(SOURCES).map((s) =>
        chip(SOURCES[s], relItems.filter((r) => r.srcs.includes(s)).length, state.rSrc.has(s), () => {
          if (state.rSrc.has(s)) state.rSrc.delete(s); else state.rSrc.add(s); render();
        })
      ));
      addGrp("尺寸分类", "", SIZES.filter((s) => relItems.some((r) => r.sc === s)).map((sc) =>
        chip(sc, relItems.filter((r) => r.sc === sc).length, state.rSize.has(sc), () => {
          if (state.rSize.has(sc)) state.rSize.delete(sc); else state.rSize.add(sc); render();
        })
      ));
      const bMap = new Map();
      for (const r of relItems) if (r.brand) bMap.set(r.brand, (bMap.get(r.brand) || 0) + 1);
      addGrp("近期活跃娃社", "前 20 家", [...bMap.entries()].sort((a, b) => b[1] - a[1]).slice(0, 20).map(([br, n]) =>
        chip(br, n, state.rBrand.has(br), () => {
          if (state.rBrand.has(br)) state.rBrand.delete(br); else state.rBrand.add(br); render();
        })
      ));
    }

    const foot = el("div", "panel-foot");
    const clr = el("button", "btn", "清除");
    clr.type = "button";
    clr.addEventListener("click", () => { resetAllFilters(); render(); });
    const cnt = state.tab === "bodies" ? filteredBodies().length : filteredReleases().length;
    const ok = el("button", "btn solid", `查看 ${fmt(cnt)} 条结果`);
    ok.type = "button";
    ok.addEventListener("click", closeOverlay);
    foot.append(clr, ok);
    dlg.replaceChildren(bar, body, foot);
  }

  // ---- Modal lifecycle
  function openModal(dlg, hash, from) {
    for (const id of ["sheet", "brief-sheet", "compare-sheet", "filters"]) {
      const other = $(id);
      if (other !== dlg && other.open) other.close();
    }
    if (from) returnTo = from;
    if (hash && typeof hash === "object" && hash.replace) history.replaceState(history.state, "", hash.replace);
    else if (typeof hash === "string") history.pushState({ ov: dlg.id }, "", hash);
    else if (!dlg.open) history.pushState({ ov: dlg.id }, "");
    if (!dlg.open) { dlg.showModal(); lock(true); }
    const sc = dlg.querySelector(".sheet-body, .panel-body");
    if (sc) sc.scrollTop = 0;
  }
  function hideOverlays() {
    for (const id of ["sheet", "brief-sheet", "compare-sheet", "filters"]) if ($(id).open) $(id).close();
    lock(false);
    if (returnTo && returnTo.isConnected) returnTo.focus({ preventScroll: true });
    returnTo = null;
  }
  function closeOverlay() {
    if (history.state && history.state.ov) history.back();
    else { hideOverlays(); if (location.hash.startsWith("#item=") || location.hash.startsWith("#body=")) history.replaceState(null, "", location.pathname + location.search); }
  }
  for (const id of ["sheet", "brief-sheet", "compare-sheet", "filters"]) {
    $(id).addEventListener("cancel", (e) => { e.preventDefault(); closeOverlay(); });
    $(id).addEventListener("click", (e) => { if (e.target === $(id)) closeOverlay(); });
  }

  // ---- master render
  function syncSortOptions() {
    const sel = $("sort");
    const opts = state.tab === "bodies"
      ? [["auto", "按尺寸分组"], ["h-desc", "身高从高到低"], ["h-asc", "身高从低到高"], ["neck-desc", "脖围从粗到细"], ["neck-asc", "脖围从细到粗"], ["price-asc", "参考价从低到高"]]
      : [["auto", "按品类分组"], ["price-desc", "价格从高到低"], ["price-asc", "价格从低到高"], ["due", "截单最近"]];
    sel.replaceChildren();
    for (const [v, l] of opts) { const o = el("option", null, l); o.value = v; sel.append(o); }
    sel.value = state.tab === "bodies" ? state.bSort : state.rSort;
  }

  function render() {
    const isRichTab = state.tab === "new" || state.tab === "bodies";
    $("sorter").hidden = !isRichTab;
    $("open-filters").hidden = !isRichTab;
    $("view-seg").hidden = !isRichTab;
    $("q").placeholder = state.tab === "bodies" ? "搜品牌、素体名、风格、肤色或混搭词（如 Imomo、73叔、软胶）"
      : state.tab === "forums" ? "搜论坛话题、娃社预警、配头讨论（如 Iplehouse、DD、Imomo）"
      : state.tab === "events" ? "搜折扣活动、截单或预警"
      : state.tab === "brands" ? "搜中英文品牌名、产地或特点"
      : "搜 BJD/MJD 新品名称、娃社、尺寸";

    renderTabs();
    renderDaysOrTape();
    renderBriefStrip();
    if (isRichTab) {
      syncSortOptions();
      $("view-grid").setAttribute("aria-pressed", String(state.view === "grid"));
      $("view-list").setAttribute("aria-pressed", String(state.view === "list"));
    }
    renderActiveTokens();
    renderFilterPanel();

    if (state.tab === "new") renderReleasesView();
    else if (state.tab === "bodies") renderBodiesView();
    else if (state.tab === "forums") renderForumsView();
    else if (state.tab === "events") renderEventsView();
    else if (state.tab === "brands") renderBrandsView();
    else renderFavView();
  }

  // ---- footer health, theme, toast, events
  function renderMeta() {
    const statusMap = { ok: ["正常", "var(--ok)"], blocked: ["受限", "var(--due)"], error: ["出错", "var(--soon)"] };
    const tbody = $("runs").querySelector("tbody");
    let bad = 0;
    for (const key of Object.keys(SOURCES)) {
      const r = (DATA.runs || {})[key] || {};
      const [txt, col] = statusMap[r.status] || ["—", "var(--ink-3)"];
      if (r.status && r.status !== "ok") bad++;
      const tr = el("tr");
      const st = el("span", "run", txt); st.style.setProperty("--c", col);
      const tdSt = el("td"); tdSt.append(st);
      tr.append(el("td", null, SOURCES[key]), tdSt, el("td", "n", String(r.new || 0)), el("td", "note", r.note || ""));
      tbody.append(tr);
    }
    const fruns = FORUMS_META.runs || {};
    const fkeys = Object.keys(fruns);
    let fbad = 0;
    if (fkeys.length) {
      $("forum-runs-wrap").hidden = false;
      const ftb = $("forum-runs").querySelector("tbody");
      for (const k of fkeys) {
        const r = fruns[k];
        if (r.status && r.status !== "ok") fbad++;
        const [txt, col] = statusMap[r.status] || ["—", "var(--ink-3)"];
        const tr = el("tr");
        const st = el("span", "run", txt); st.style.setProperty("--c", col);
        const tdSt = el("td"); tdSt.append(st);
        tr.append(el("td", null, r.name || k), el("td", null, FORUM_CATS[r.cat] || r.cat || ""), tdSt, el("td", "n", String(r.count || 0)), el("td", "note", r.note || ""));
        ftb.append(tr);
      }
    }
    const m = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})/.exec(DATA.updated || "");
    if (m) {
      const gap = daysTo(m[1]);
      const when = gap === 0 ? `今天 ${m[2]}` : gap === -1 ? `昨天 ${m[2]}` : `${md(m[1])} ${m[2]}`;
      $("fresh").append(el("span", bad ? "dot bad" : "dot"), when);
    }
    const health = $("foot-health");
    if (health) {
      const parts = [`${Object.keys(SOURCES).length - bad}/${Object.keys(SOURCES).length} 新品站正常`];
      if (fkeys.length) parts.push(`${fkeys.length - fbad}/${fkeys.length} 论坛源正常`);
      health.replaceChildren(el("span", "dot"), parts.join(" · "));
      health.classList.toggle("bad", bad > 0 || fbad > 0);
    }
  }

  const THEMES = { auto: ["auto", "外观：跟随系统"], light: ["sun", "外观：浅色"], dark: ["moon", "外观：深色"] };
  function paintTheme() {
    const mode = document.documentElement.dataset.theme || "auto";
    const b = $("theme");
    b.replaceChildren(icon(THEMES[mode][0]));
    b.title = THEMES[mode][1];
    b.setAttribute("aria-label", THEMES[mode][1]);
  }
  $("theme").addEventListener("click", () => {
    const order = ["auto", "light", "dark"];
    const next = order[(order.indexOf(document.documentElement.dataset.theme || "auto") + 1) % 3];
    if (next === "auto") { delete document.documentElement.dataset.theme; localStorage.removeItem("bjd-theme"); }
    else { document.documentElement.dataset.theme = next; localStorage.setItem("bjd-theme", next); }
    paintTheme();
  });

  let toastTimer = 0;
  function toast(msg) {
    const b = $("toast");
    b.textContent = msg; b.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { b.hidden = true; }, 1900);
  }

  // ---- controls wiring
  let tq = 0;
  $("q").addEventListener("input", (e) => {
    clearTimeout(tq);
    tq = setTimeout(() => {
      state.q = e.target.value.trim().toLowerCase();
      state.words = state.q.split(/\s+/).filter(Boolean);
      if (state.words.length && state.tab === "new") state.day = "all";
      render();
    }, 150);
  });
  $("sort").addEventListener("change", (e) => {
    if (state.tab === "bodies") state.bSort = e.target.value;
    else state.rSort = e.target.value;
    render();
  });
  $("open-filters").addEventListener("click", () => {
    openModal($("filters"), null, $("open-filters"));
    renderFilterPanel();
  });
  $("reset").addEventListener("click", () => { resetAllFilters(); render(); });
  for (const v of ["grid", "list"]) {
    $(`view-${v}`).addEventListener("click", () => { state.view = v; store.set("bjd-view", v); render(); });
  }
  const updateStuck = () => {
    const off = window.matchMedia("(min-width: 820px)").matches ? 56 : 0;
    $("bar").classList.toggle("stuck", $("bar-top").getBoundingClientRect().top <= off + 1);
  };
  window.addEventListener("scroll", updateStuck, { passive: true });
  window.addEventListener("resize", updateStuck, { passive: true });
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target && e.target.tagName) || "");
    if ($("sheet").open && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
      const kind = $("sheet").dataset.kind;
      const key = $("sheet").dataset.key;
      const at = queue.findIndex((entry) => entry.it && (kind === "body" ? entry.it.id === key : entry.it.k === key));
      const target = at < 0 ? null : queue[at + (e.key === "ArrowLeft" ? -1 : 1)];
      if (target && target.it) {
        if (target.it._kind === "body") openBodySheet(target.it, { swap: true });
        else openReleaseSheet(target.it, { swap: true });
      }
    } else if (e.key === "/" && !typing && !$("sheet").open && !$("filters").open && !$("brief-sheet").open && !$("compare-sheet").open) {
      e.preventDefault(); $("q").focus();
    }
  });

  // URL hash handling
  function applyHash() {
    const h = location.hash;
    const mTab = /^#tab=(new|bodies|forums|events|brands|fav)$/.exec(h);
    if (mTab) { state.tab = mTab[1]; render(); return; }
    const mItem = /^#item=(.+)$/.exec(h);
    if (mItem) {
      const it = relByKey.get(decodeURIComponent(mItem[1]));
      if (it) { openReleaseSheet(it); return; }
    }
    const mBody = /^#body=(.+)$/.exec(h);
    if (mBody) {
      const b = bodyById.get(decodeURIComponent(mBody[1]));
      if (b) { state.tab = "bodies"; render(); openBodySheet(b); return; }
    }
  }
  window.addEventListener("popstate", () => {
    if (!/^#(item|body)=/.test(location.hash)) hideOverlays();
    applyHash();
  });

  // Check version.json for newer builds when returning to an open tab
  let lastVerCheck = Date.now();
  async function checkNewer() {
    if (document.visibilityState !== "visible" || Date.now() - lastVerCheck < 5 * 60e3) return;
    lastVerCheck = Date.now();
    try {
      const res = await fetch("version.json", { cache: "no-store" });
      if (res.ok) {
        const latest = String((await res.json()).updated || "");
        if (latest && latest > (DATA.updated || "")) $("newer").hidden = false;
      }
    } catch (e) {}
  }
  document.addEventListener("visibilitychange", checkNewer);
  $("newer").addEventListener("click", () => location.reload());

  // Init
  renderMeta();
  paintTheme();
  renderCompareDock();
  updateStuck();
  const initTab = /^#tab=(new|bodies|forums|events|brands|fav)$/.exec(location.hash);
  if (initTab) state.tab = initTab[1];
  render();
  if (/^#(item|body)=/.test(location.hash)) applyHash();
})();
