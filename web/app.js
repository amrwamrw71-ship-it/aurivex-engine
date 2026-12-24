/* Aurivex private edition — single-page app (no build step). */
(function () {
  "use strict";

  // ------------------------------------------------------------ helpers
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (v, d = 0) => (v == null ? "—" : (v * 100).toFixed(d) + "%");
  const fx = (v, d = 2) => (v == null || isNaN(v) ? "—" : Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const sgn = (v, d = 2) => (v == null ? "—" : (v > 0 ? "+" : "") + Number(v).toFixed(d));
  const dirWord = (d) => (d === 1 ? "شراء" : "بيع");
  const dirTag = (d) => `<span class="tag ${d === 1 ? "up" : "down"}">${d === 1 ? "▲ شراء" : "▼ بيع"}</span>`;
  // real time even when this computer's clock is wrong (the server knows the offset from the internet)
  let clockSkew = 0;
  const realNow = () => Date.now() / 1000 + clockSkew;
  const ago = (ts) => {
    if (!ts) return "—";
    const s = realNow() - ts;
    if (s < 60) return "الآن";
    if (s < 3600) return `قبل ${Math.round(s / 60)} د`;
    if (s < 86400) return `قبل ${Math.round(s / 3600)} س`;
    return `قبل ${Math.round(s / 86400)} يوم`;
  };
  const fmtMin = (m) => (m < 60 ? `${m} دقيقة` : m < 1440 ? `${Math.floor(m / 60)} س ${m % 60} د` : `${Math.floor(m / 1440)} يوم`);
  const dt = (iso) => (iso ? new Date(iso).toLocaleString("ar-EG-u-nu-latn", { dateStyle: "short", timeStyle: "short" }) : "—");
  const state = { instruments: {}, now: null, user: null, charts: [] };
  const dec = (sym) => (state.instruments[sym] ? state.instruments[sym].decimals : 2);
  const px = (sym, v) => fx(v, dec(sym));

  async function api(path, opts = {}) {
    const r = await fetch(path, {
      method: opts.method || "GET", credentials: "same-origin",
      headers: opts.body ? { "Content-Type": "application/json" } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    if (r.status === 401) { showLogin(); throw new Error("auth"); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail || "خطأ في الخادم");
    return data;
  }
  function toast(msg, ms = 2600) {
    const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden");
    clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), ms);
  }
  function modal(html) { $("#modalBody").innerHTML = html; $("#modal").classList.remove("hidden"); }
  function closeModal() { $("#modal").classList.add("hidden"); $("#modalBody").innerHTML = ""; }
  $("#modalClose").onclick = closeModal;
  $("#modal").onclick = (e) => { if (e.target.id === "modal") closeModal(); };
  function clearCharts() { state.charts.forEach((c) => { try { c.remove(); } catch (_) {} }); state.charts = []; }
  const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

  // ------------------------------------------------------------ icons (hand-drawn line set, 24px grid)
  const ICON = {
    wallet: '<rect x="3" y="6" width="18" height="14" rx="2.5"/><path d="M3 10h18"/><path d="M16 15h2"/><path d="M6 6 15 3l1 3"/>',
    invest: '<path d="M4 20h16"/><path d="M6 16v-3M10 16V9M14 16v-5M18 16V6"/><path d="m5 9 5-4 4 3 5-5"/>',
    robot: '<rect x="5" y="8" width="14" height="11" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3.5" r="1"/><circle cx="9.5" cy="13" r="1.2" fill="currentColor"/><circle cx="14.5" cy="13" r="1.2" fill="currentColor"/><path d="M9.5 16.5h5"/>',
    coin: '<circle cx="12" cy="12" r="8.5"/><path d="M9.5 9.5h3.5a1.6 1.6 0 0 1 0 3.2H10m0 0h3.6a1.6 1.6 0 0 1 0 3.2H9.5M11 8v1.5M11 15.9v1.6"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
    radar: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12 18.5 5.5"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/>',
    bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M7 12h10"/>',
    chart: '<path d="M4 20V4"/><path d="M4 20h16"/><path d="m7 15 4-5 3 3 5-6"/>',
    calendar: '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    paper: '<path d="M12 3 3 8l9 5 9-5z"/><path d="m3 13 9 5 9-5"/>',
    journal: '<path d="M6 3h11a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6z"/><path d="M6 3a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2M9 8h6M9 12h6"/>',
    flask: '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
    ban: '<circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/>',
    shield: '<path d="M12 3 4.5 6v5.5c0 4.6 3.1 8.1 7.5 9.5 4.4-1.4 7.5-4.9 7.5-9.5V6z"/><path d="m9 12 2 2 4-4"/>',
    chain: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    bell: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
    power: '<path d="M12 3v9"/><path d="M6.4 6.6a8 8 0 1 0 11.2 0"/>',
    sliders: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4 6.5 6.5 0 0 0 20 14.5z"/>',
    send: '<path d="M21 3 10 14"/><path d="m21 3-7 18-4-7-7-4z"/>',
    volume: '<path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/>',
    alert: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
  };
  const ic = (name, size = 18) => `<svg class="i" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[name] || ""}</svg>`;

  // ------------------------------------------------------------ theme
  const savedTheme = localStorage.getItem("aurivex-theme");
  if (savedTheme) document.documentElement.setAttribute("data-theme", savedTheme);
  $("#themeBtn").onclick = () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("aurivex-theme", next);
    route();
  };

  // ------------------------------------------------------------ routing
  const PAGES = [
    { group: "اليوم" },
    { id: "home", ic: "home", t: "مركز التحكم", b: "الرئيسية" },
    { id: "watch", ic: "radar", t: "رصد الأسواق", b: "الرصد" },
    { id: "signals", ic: "bolt", t: "الإشارات", b: "الإشارات" },
    { id: "markets", ic: "globe", t: "الأسواق المباشرة", b: "الأسواق" },
    { id: "chart", ic: "chart", t: "منصة التحليل" },
    { id: "chat", ic: "send", t: "المحادثة" },
    { id: "coins", ic: "coin", t: "العملات الجديدة" },
    { id: "calendar", ic: "calendar", t: "التقويم الاقتصادي" },
    { group: "حساباتي" },
    { id: "accounts", ic: "robot", t: "الروبوت والحسابات", b: "الروبوت" },
    { id: "invest", ic: "invest", t: "الاستثمار طويل المدى" },
    { id: "paper", ic: "wallet", t: "التداول التجريبي" },
    { id: "journal", ic: "journal", t: "سجل صفقاتي الحقيقية" },
    { id: "risk", ic: "shield", t: "أدوات المخاطر" },
    { group: "الإثبات" },
    { id: "ledger", ic: "chain", t: "السجل المختوم" },
    { id: "lab", ic: "flask", t: "مختبر الاستراتيجيات" },
    { id: "notrade", ic: "ban", t: "لماذا لا صفقة؟" },
    { id: "reports", ic: "chart", t: "التقارير والارتباط" },
    { group: "النظام" },
    { id: "control", ic: "sliders", t: "التشغيل والتنبيهات" },
    { id: "scanner", ic: "scan", t: "الماسح الذكي" },
    { id: "health", ic: "shield", t: "صحة البيانات والخدمة" },
    { id: "settings", ic: "gear", t: "الإعدادات" },
    { id: "guide", ic: "book", t: "دليل الاستخدام" },
    { id: "roadmap", ic: "flask", t: "خارطة التطوير (79 اقتراحاً)" },
    { id: "more", ic: "sliders", t: "كل الصفحات", hidden: true, b: "المزيد" },
  ];
  function buildNav() {
    $("#nav").innerHTML = PAGES.filter((p) => !p.hidden).map((p) => p.group ? `<div class="nav-group">${p.group}</div>` :
      `<a href="#/${p.id}" data-p="${p.id}">${ic(p.ic)}<span>${p.t}</span></a>`).join("");
    $("#bnav").innerHTML = PAGES.filter((p) => p.b).map((p) => `<a href="#/${p.id}" data-p="${p.id}">${ic(p.ic, 20)}<span>${p.b}</span></a>`).join("");
  }
  window.addEventListener("hashchange", route);
  async function route() {
    const [, page = "home", arg] = location.hash.split("/");
    const p = PAGES.find((x) => x.id === page) || PAGES[1];
    document.querySelectorAll("[data-p]").forEach((a) => a.classList.toggle("active", a.dataset.p === p.id));
    $("#pageTitle").textContent = p.t;
    clearCharts();
    if (!$("#modal").classList.contains("hidden")) closeModal();
    const view = $("#view");
    view.classList.remove("enter");
    view.innerHTML = '<div class="sk-grid" aria-label="جارٍ التحميل"><div class="skeleton a"></div><div class="skeleton b"></div><div class="skeleton c"></div></div>';
    try { await VIEWS[p.id](view, arg ? decodeURIComponent(arg) : undefined); void view.offsetWidth; view.classList.add("enter"); }
    catch (e) { if (e.message !== "auth") view.innerHTML = `<div class="empty"><b>تعذّر التحميل</b>${esc(e.message)}</div>`; }
  }

  // ------------------------------------------------------------ shared renderers
  // Hallmark (دمغة): every signal is sealed in the ledger before its result, like gold is
  // assayed and stamped before it is sold. Engraved while active, filled on a win, struck on a loss.
  const BADGE = { XAUUSD: "Au", XAGUSD: "Ag", WTI: "Oil", US500: "SPX", NAS100: "NDX", US30: "DJI", GER40: "DAX", BTCUSD: "₿", ETHUSD: "Ξ" };
  function badge(sym) {
    const i = state.instruments[sym] || {};
    if (window.AurivexSymIcon) return `<span class="sym-badge sym-pic" aria-hidden="true">${window.AurivexSymIcon(sym, i.asset_class)}</span>`;
    const txt = BADGE[sym] || (i.asset_class === "forex" ? sym.slice(0, 3) : sym.replace(/USD$/, "").slice(0, 4));
    return `<span class="sym-badge c-${esc(i.asset_class || "x")}" aria-hidden="true">${esc(txt)}</span>`;
  }
  function hallmark(sg, size = 64, press = false) {
    const st = sg.status === "ACTIVE" || !sg.status ? "live" : sg.outcome === "win" ? "won" : "lost";
    const h = String(sg.ledger_hash || sg.id || "").slice(0, 6);
    const when = sg.published_at ? new Date(sg.published_at * 1000).toLocaleDateString("en-GB", { day: "2-digit", month: "short" }) : "";
    return `<svg class="hallmark hm-${st} ${press ? "press" : ""}" width="${size}" height="${size}" viewBox="0 0 64 64" role="img" aria-label="دمغة ${esc(sg.grade || "")} ${esc(h)}">
      <circle cx="32" cy="32" r="30" class="hm-ring"/><circle cx="32" cy="32" r="25.5" class="hm-ring2"/>
      <text x="32" y="36.5" class="hm-grade">${esc(sg.grade || "·")}</text>
      <text x="32" y="47" class="hm-hash">${esc(h)}</text><text x="32" y="22" class="hm-date">${esc(when)}</text>
      ${st === "lost" ? '<path d="M14 50 50 14" class="hm-strike"/>' : ""}</svg>`;
  }
  // Price ladder: target, entry and stop on one vertical scale, so the distances read at a glance.
  function ladder(sg, live) {
    const d = sg.direction, z = sg.entry_zone || [sg.entry, sg.entry];
    const hi = Math.max(sg.target, sg.stop), lo = Math.min(sg.target, sg.stop), span = hi - lo || 1;
    const pos = (v) => Math.min(100, Math.max(0, ((hi - v) / span) * 100));
    const row = (cls, label, v) => `<div class="lad-row ${cls}" style="top:${pos(v)}%"><span>${label}</span><b class="num">${px(sg.symbol, v)}</b></div>`;
    let np = live && live.price != null ? pos(live.price) : null;
    if (np != null) [pos(sg.target), pos(sg.entry), pos(sg.stop)].forEach((r) => { if (Math.abs(np - r) < 11) np = r + (np >= r ? 11 : -11); });
    if (np != null) np = Math.min(100, Math.max(0, np));
    const now = np != null ? `<div class="lad-now" style="top:${np}%"><span>الآن</span><b class="num">${px(sg.symbol, live.price)}</b></div>` : "";
    return `<div class="ladder ${d === 1 ? "long" : "short"}">
      <div class="lad-rail"><i class="lad-win" style="top:${Math.min(pos(sg.target), pos(sg.entry))}%;height:${Math.abs(pos(sg.entry) - pos(sg.target))}%"></i>
        <i class="lad-loss" style="top:${Math.min(pos(sg.stop), pos(sg.entry))}%;height:${Math.abs(pos(sg.entry) - pos(sg.stop))}%"></i>
        <i class="lad-zone" style="top:${pos(Math.max(z[0], z[1]))}%;height:${Math.max(2, Math.abs(pos(z[0]) - pos(z[1])))}%"></i></div>
      <div class="lad-labels">${row("t", "الهدف", sg.target)}${row("e", "الدخول", sg.entry)}${row("s", "الوقف", sg.stop)}${now}</div></div>`;
  }
  function signalCard(sg) {
    const closed = sg.status !== "ACTIVE";
    const res = closed ? `<span class="tag ${sg.outcome === "win" ? "up" : "down"}">${sg.outcome === "win" ? "ربح" : "خسارة"} <span class="num">${sgn(sg.r_result)}R</span></span>` : '<span class="tag brand">نشطة</span>';
    return `<article class="sig ${sg.direction === 1 ? "long" : "short"}" data-sig="${esc(sg.id)}" tabindex="0">
      <header class="sig-head"><div><div class="row">${badge(sg.symbol)}${dirTag(sg.direction)}<b class="sig-name">${esc(sg.name_ar)}</b>${res}</div>
        <div class="muted small">${esc(sg.strategy_ar)}، إطار ${esc(sg.timeframe)}، ${ago(sg.published_at)}</div></div>${hallmark(sg, 56)}</header>
      <div class="sig-body">${ladder(sg, state.prices && state.prices[sg.symbol])}
        <dl class="sig-facts"><div><dt>العائد إلى المخاطرة</dt><dd class="num">1 : ${sg.rr}</dd></div>
          <div><dt>فوز الاستراتيجية في الاختبار</dt><dd class="num">${pct(sg.stats && sg.stats.win_rate)}</dd></div>
          <div><dt>اتفاق الوكلاء</dt><dd class="num">${pct(sg.score)}</dd></div></dl></div>
    </article>`;
  }
  // Time Machine: a race between target and stop over 5,000 replays, with the break-even mark.
  function tmBar(tm, compact, wr) {
    if (!tm || tm.p_target == null) return compact ? "" : '<p class="muted small">آلة الزمن غير متاحة لهذه الإشارة (بيانات غير كافية).</p>';
    const decided = tm.p_target + tm.p_stop;
    const share = decided ? tm.p_target / decided : 0;
    const lvl = tm.verdict ? tm.verdict.level : "weak";
    return `<div class="tm ${compact ? "tm-compact" : ""}" title="الهدف أولاً ${pct(tm.p_target)} · الوقف أولاً ${pct(tm.p_stop)}">
      <div class="tm-head"><span>آلة الزمن</span><b class="num tm-${lvl}">${pct(share)}</b><span class="muted">الهدف قبل الوقف (الأساس)</span></div>
      <div class="tm-track"><i class="tm-win" style="width:${(tm.p_target * 100).toFixed(1)}%"></i><i class="tm-none" style="width:${(tm.p_neither * 100).toFixed(1)}%"></i><i class="tm-loss" style="width:${(tm.p_stop * 100).toFixed(1)}%"></i>
        <em class="tm-be" style="inset-inline-start:${(tm.breakeven * 100).toFixed(1)}%"></em></div>
      ${compact ? "" : `<div class="tm-legend small"><span><i class="tm-win"></i> الهدف أولاً ${pct(tm.p_target)}</span><span><i class="tm-none"></i> لا هذا ولا ذاك ${pct(tm.p_neither)}</span><span><i class="tm-loss"></i> الوقف أولاً ${pct(tm.p_stop)}</span><span><em class="tm-be-key"></em> نقطة التعادل ${pct(tm.breakeven)}</span></div>
      <p class="small">${esc(tm.verdict ? tm.verdict.ar : "")}</p>
      ${wr != null ? `<p class="small tm-edge">هذه نسبة <b>الأساس</b>: ما يحدث لو تحرك السوق عشوائياً كعادته. الاستراتيجية فازت تاريخياً في <b class="num">${pct(wr)}</b> من صفقاتها خارج العينة، أي ${wr > share ? `أفضلية <b class="up num">+${Math.round((wr - share) * 100)}</b> نقطة فوق الأساس` : `<b class="down">بلا أفضلية</b> فوق الأساس`}.</p>` : ""}
      <p class="small muted">أُعيد تشغيل آخر ${tm.lookback} شمعة من السوق نفسه ${Number(tm.paths).toLocaleString("en-US")} مرة بقواعد متحفظة (إذا لُمس الوقف والهدف في الشمعة نفسها تُحسب خسارة). تقدير إحصائي من التاريخ، وليس توقعاً، ولا يرى الأخبار المفاجئة.</p>`}
    </div>`;
  }
  function bindSignalClicks(root) {
    root.querySelectorAll("[data-sig]").forEach((el) => {
      el.onclick = () => openSignal(el.dataset.sig);
      el.onkeydown = (e) => { if (e.key === "Enter") openSignal(el.dataset.sig); };
    });
  }
  // Trade ticket: what to do, how big, what you can lose and win, and the checks it passed.
  async function openSignal(id) {
    const [s, size, tm] = await Promise.all([
      api("/api/signals/" + encodeURIComponent(id)),
      api("/api/signals/" + encodeURIComponent(id) + "/size").catch(() => null),
      api("/api/signals/" + encodeURIComponent(id) + "/timemachine").catch(() => null)]);
    const a = s.agents, st = s.stats || {};
    const vote = (v) => `<li class="ag ${v.vote > 0 ? "ok" : v.vote < 0 ? "no" : "mid"}"><span class="ag-mark">${ic(v.vote > 0 ? "check" : v.vote < 0 ? "x" : "clock", 14)}</span><div><b>${esc(v.name_ar)}</b>${v.mandatory ? '<span class="tag">إلزامي</span>' : ""}<p>${esc(v.reason)}</p></div></li>`;
    const loss = size && size.risk_amount != null ? size.risk_amount : null;
    const win = loss != null ? loss * s.rr : null;
    const decided = tm && tm.p_target != null ? tm.p_target + tm.p_stop : 0;
    const base = decided ? tm.p_target / decided : null;
    const edge = base != null && st.win_rate != null ? st.win_rate - base : null;
    const checks = [
      [s.rr >= 1, "الربح المحتمل أكبر من الخسارة", `1 : ${s.rr}`],
      [edge != null && edge >= 0.05, "أفضلية فوق حركة السوق العادية", edge != null ? `${edge >= 0 ? "+" : ""}${Math.round(edge * 100)} نقطة` : "—"],
      [(st.expectancy || 0) >= 0.1, "متوسط ربح موجب بعد التكاليف", `${sgn(st.expectancy)}R`],
      [!(s.news_ahead || []).length, "لا أخبار قوية خلال الصفقة", (s.news_ahead || []).length ? "انتبه" : "نظيف"],
    ];
    const open = s.status === "ACTIVE";
    modal(`<article class="ticket ${s.direction === 1 ? "long" : "short"}">
      <header class="tk-head">${hallmark(s, 76)}
        <div class="tk-title"><div class="tk-side">${s.direction === 1 ? "شراء" : "بيع"}</div><h2>${esc(s.name_ar)}</h2>
          <p>${esc(s.strategy_ar)}، إطار ${esc(s.timeframe)}، الدرجة ${esc(s.grade)}، ${ago(s.published_at)}</p></div>
        ${open ? '<span class="tag brand">نشطة</span>' : `<span class="tag ${s.outcome === "win" ? "up" : "down"}">${s.outcome === "win" ? "ربح" : "خسارة"} <span class="num">${sgn(s.r_result)}R</span></span>`}</header>

      <section class="tk-levels">
        <div><span>Entry الدخول</span><b class="num">${px(s.symbol, s.entry_zone[0])} – ${px(s.symbol, s.entry_zone[1])}</b></div>
        <div class="lv-stop"><span>SL وقف الخسارة</span><b class="num">${px(s.symbol, s.stop)}</b></div>
        <div class="lv-tgt"><span>TP1 (أغلق النصف)</span><b class="num">${px(s.symbol, s.tp1 != null ? s.tp1 : s.entry + 0.5 * (s.target - s.entry))}</b></div>
        <div class="lv-tgt"><span>TP2 الهدف الكامل</span><b class="num">${px(s.symbol, s.tp2 != null ? s.tp2 : s.target)}</b></div>
      </section>
      ${s.obstacle ? `<div class="tk-obstacle">${ic("shield", 14)} أقرب عائق قبل الهدف: <b>${esc(s.obstacle.name)}</b> عند <b class="num">${px(s.symbol, s.obstacle.price)}</b> (${Math.round(s.obstacle.share * 100)}% من الطريق). قد يتباطأ السعر عنده.</div>` : ""}
      ${s.levels ? `<div class="tk-levels"><span>قمة أمس <b class="num">${px(s.symbol, s.levels.pdh)}</b></span><span>قاع أمس <b class="num">${px(s.symbol, s.levels.pdl)}</b></span><span>المحور <b class="num">${px(s.symbol, s.levels.pivot)}</b></span><span>R1 <b class="num">${px(s.symbol, s.levels.r1)}</b></span><span>S1 <b class="num">${px(s.symbol, s.levels.s1)}</b></span></div>` : ""}
      <section class="tk-meta">${s.quality ? `<span>الجودة ${qBadge(s.quality)} <b>${esc(s.quality.band)}</b></span>` : ""}<span>الإطار <b class="num">${esc(s.timeframe)}</b></span><span>R:R <b class="num">1 : ${s.rr}</b></span>
        <span>الحالة <b>${open ? "نشطة" : s.status === "EXPIRED" ? "انتهت صلاحيتها" : s.outcome === "win" ? "ربح" : "خسارة"}</b></span>
        ${s.valid_until ? `<span>صالحة حتى <b class="num">${new Date(s.valid_until * 1000).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</b></span>` : ""}
        <span>الإدارة <b>عند TP1 انقل الوقف إلى الدخول</b></span></section>

      <section class="tk-money">
        <div class="tk-size"><span>الحجم المقترح</span><b>${size && size.text_ar ? esc(size.text_ar.split(" (")[0]) : "—"}</b>
          <small>حسب رصيد <span class="num">$${fx(size ? size.balance : 0, 0)}</span> ومخاطرة <span class="num">${size ? size.account_risk : "—"}%</span>، تغيّرهما من «التشغيل والتنبيهات»</small></div>
        ${loss != null ? `<div class="tk-scale"><div class="sc-loss" style="flex:1"><span>إذا ضرب الوقف</span><b class="num">−$${fx(loss)}</b></div>
          <div class="sc-win" style="flex:${Math.max(0.3, s.rr)}"><span>إذا وصل الهدف</span><b class="num">+$${fx(win)}</b></div></div>` : ""}
        ${size && size.too_big ? '<p class="tk-warn">حسابك صغير على هذه الصفقة: حتى أصغر حجم يتجاوز نسبة المخاطرة التي اخترتها. الأفضل تخطيها.</p>' : ""}
      </section>

      <section class="tk-companion" id="companion"></section>

      <section class="tk-checks">${checks.map(([ok, t, v]) => `<div class="${ok ? "ok" : "no"}">${ic(ok ? "check" : "x", 15)}<span>${t}</span><b class="num">${v}</b></div>`).join("")}</section>

      <section class="tk-visual"><div>${ladder(s, state.prices && state.prices[s.symbol])}</div><div>${tmBar(tm, false, st.win_rate)}</div></section>

      <details class="tk-more"><summary>لماذا هذه الإشارة؟</summary><p class="pre">${esc(s.explanation)}</p>
        <ul class="agents">${[...a.agree, ...a.neutral, ...a.disagree].map(vote).join("")}</ul></details>
      <details class="tk-more"><summary>الاختبار الإحصائي (خارج العينة، بعد التكاليف)</summary>
        <dl class="tk-stats"><div><dt>صفقات الاختبار</dt><dd class="num">${st.n}</dd></div><div><dt>نسبة الفوز</dt><dd class="num">${pct(st.win_rate)} <small>(${pct(st.wr_low)} إلى ${pct(st.wr_high)})</small></dd></div>
          <div><dt>معامل الربح</dt><dd class="num">${fx(st.profit_factor)}</dd></div><div><dt>متوسط الربح لكل صفقة</dt><dd class="num">${sgn(st.expectancy)}R</dd></div></dl>
        <p class="small muted">المدى بين القوسين هو مجال الثقة 95%. اتفاق الوكلاء (${pct(s.score)}) ليس احتمال الفوز.</p></details>
      <details class="tk-more"><summary>الختم في السجل</summary><div class="hash">${esc(s.ledger_hash)}</div>
        <p class="small muted">وقت الشمعة ${dt(s.bar_time)}، المصدر ${esc(s.source)}، تنتهي بعد ${s.expires_bars} شمعة.</p></details>

      <footer class="tk-foot">${open ? `<button class="btn primary big" id="takeBtn">${ic("check", 16)} نفّذها تجريبياً</button>` : ""}
        <a class="btn big" href="#/chart/${esc(s.symbol)}:${esc(s.timeframe)}" onclick="document.getElementById('modal').classList.add('hidden')">${ic("chart", 16)} افتح الرسم</a>
        <p class="small faint">تحليل آلي وليس نصيحة استثمارية. نفّذ بيدك لدى وسيطك.</p></footer>
    </article>`);
    companion(s, size);
    const tb = $("#takeBtn");
    if (tb) tb.onclick = async () => {
      try { const r = await api("/api/paper/take", { method: "POST", body: { signal_id: s.id } }); toast(`فُتحت تجريبياً: ${fx(r.lots, 3)} لوت، مخاطرة $${fx(r.risk_amount)}`); closeModal(); }
      catch (e) { toast(e.message, 4000); }
    };
  }
  // Trade companion: follows one trade from waiting to exit and says exactly what to press now.
  async function companion(s, size) {
    const box = $("#companion"); if (!box) return;
    let st = { stage: s.status === "ACTIVE" ? "wait" : "closed" };
    try { st = await api("/api/signals/" + encodeURIComponent(s.id) + "/stage"); } catch (_) {}
    const side = s.direction === 1 ? "Buy (شراء)" : "Sell (بيع)";
    const vol = size && size.text_ar ? size.text_ar.split(" (")[0] : "الحجم المقترح";
    const tp1 = s.tp1 != null ? s.tp1 : s.entry + 0.5 * (s.target - s.entry), tp2 = s.tp2 != null ? s.tp2 : s.target;
    const steps = [
      ["wait", "انتظر الدخول", `السعر ${st.price != null ? "الآن " + px(s.symbol, st.price) : ""} خارج منطقة الدخول. لا تفعل شيئاً، سأنبهك بـ«استعد» ثم «ادخل الآن».`],
      ["enter", "ادخل الآن", `في منصة وسيطك: افتح ${esc(s.name_ar)} ← اضغط <b>${side}</b> ← الحجم <b class="num">${esc(vol)}</b> ← Stop Loss <b class="num">${px(s.symbol, s.stop)}</b> ← Take Profit <b class="num">${px(s.symbol, tp2)}</b> ← تأكيد. وإذا ابتعد السعر عن المنطقة فلا تطارده.`],
      ["tp1", "TP1: احمِ الصفقة", `عند <b class="num">${px(s.symbol, tp1)}</b>: أغلق نصف الحجم، ثم عدّل Stop Loss إلى سعر الدخول <b class="num">${px(s.symbol, s.entry)}</b>. الصفقة صارت بلا خسارة.`],
      ["closed", "الخروج", `يُغلق الباقي عند TP2 <b class="num">${px(s.symbol, tp2)}</b> أو عند الوقف، أو تنتهي صلاحية التوصية. سأرسل لك النتيجة.`],
    ];
    const order = ["wait", "enter", "tp1", "closed"];
    const cur = st.stage === "cancelled" ? -1 : order.indexOf(st.stage);
    box.innerHTML = `<h3 class="cmp-title">${ic("target", 16)} مرافق الصفقة ${st.stage === "cancelled" ? '<span class="tag down">أُلغيت: كسر السعر مستوى الإلغاء قبل الدخول، لا تدخل</span>' : ""}</h3>
      <ol class="cmp">${steps.map(([k, t, d], i) => `<li class="${i < cur ? "done" : i === cur ? "now" : ""}"><b>${t}${i === cur ? ' <span class="tag brand">الآن</span>' : ""}</b><p>${d}</p></li>`).join("")}</ol>`;
    if (s.status === "ACTIVE" && st.stage !== "cancelled") setTimeout(() => { if ($("#companion")) companion(s, size); }, 20000);
  }

  function weatherGrid(w) {
    return `<div class="wx">${w.map((x) => `<div class="wx-item" data-chart="${esc(x.symbol)}">
      <div class="row spread"><span><span class="status-dot s-${esc(x.status)}"></span> <b>${esc(x.name_ar || x.symbol)}</b></span><span class="tag">${esc(x.label)}</span></div>
      <div class="px num">${x.price != null ? px(x.symbol, x.price) : "—"}</div>
      <div class="row spread small"><span class="num ${x.change_pct >= 0 ? "up" : "down"}">${x.change_pct != null ? sgn(x.change_pct) + "%" : ""}</span><span class="muted">${esc(x.regime_ar || "")}</span></div></div>`).join("")}</div>`;
  }
  function bindChartLinks(root) {
    root.querySelectorAll("[data-chart]").forEach((el) => el.onclick = () => (location.hash = "#/chart/" + el.dataset.chart + ":4h"));
  }
  function lineChart(el, points, color) {
    const ch = LightweightCharts.createChart(el, {
      layout: { background: { color: "transparent" }, textColor: cssVar("--text-2"), fontFamily: "JetBrains Mono, monospace" },
      grid: { vertLines: { visible: false }, horzLines: { color: cssVar("--line") } },
      rightPriceScale: { borderVisible: false }, timeScale: { visible: false }, handleScroll: false, handleScale: false,
    });
    const s = ch.addAreaSeries({ lineColor: color, topColor: color + "40", bottomColor: color + "05", lineWidth: 2 });
    s.setData(points.map((v, i) => ({ time: i + 1, value: v })));
    ch.timeScale().fitContent();
    state.charts.push(ch);
    new ResizeObserver(() => ch.applyOptions({ width: el.clientWidth, height: el.clientHeight })).observe(el);
  }

  // ------------------------------------------------------------ views
  const VIEWS = {};

  function nextDecision(o) {
    const off = (state.settings || {}).scanner_on === false;
    const rank = (x) => ({ A: 3, B: 2, C: 1 }[x.grade] || 0) + (x.score || 0);
    const best = [...o.active].filter((x) => x.rr >= 1).sort((a, b) => rank(b) - rank(a))[0];
    const quick = `<div class="quick"><a href="#/watch/gold">${ic("radar", 16)} رصد الذهب</a><a href="#/watch/forex">${ic("radar", 16)} الفوركس</a>
      <a href="#/watch/crypto">${ic("radar", 16)} الكريبتو</a><a href="#/watch/meme">${ic("bolt", 16)} الميم</a><a href="#/control">${ic("sliders", 16)} التشغيل والتنبيهات</a></div>`;
    if (best) {
      const tm = best.timemachine, wr = best.stats && best.stats.win_rate;
      return `<section class="decision panel" data-sig="${esc(best.id)}" tabindex="0">
        <div class="dc-head"><div><div class="greet">القرار التالي${o.active.length > 1 ? `، الأقوى من ${o.active.length} إشارات نشطة` : ""}</div>
          <h2>${dirTag(best.direction)} ${esc(best.name_ar)}</h2><p class="muted">${esc(best.strategy_ar)}، إطار ${esc(best.timeframe)}. اضغط للتفاصيل وسبب كل وكيل.</p></div>${hallmark(best, 84)}</div>
        <div class="dc-body">${ladder(best, state.prices && state.prices[best.symbol])}<div class="dc-side">${tmBar(tm, false, wr)}</div></div>
        <p class="small faint">تحليل آلي وليس نصيحة استثمارية. نفّذ بيدك وبحجم مناسب.</p>${quick}</section>`;
    }
    return `<section class="decision panel empty-decision"><div class="dc-head"><div><div class="greet">القرار التالي</div>
      <h2>${off ? "الماسح متوقف" : "لا صفقة الآن"}</h2>
      <p class="muted">${off ? "شغّله من «التشغيل والتنبيهات» لتعود الإشارات." : "لا توجد فرصة اجتازت كل الفحوص في هذه اللحظة. غياب الصفقة قرار أيضاً: الماسح يعمل كل 5 دقائق، وسيصلك تنبيه بصوت فور ظهور إشارة."} <a href="#/notrade">لماذا لا صفقة؟</a></p></div>
      <svg class="hallmark hm-empty" width="84" height="84" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="30" class="hm-ring"/><circle cx="32" cy="32" r="25.5" class="hm-ring2"/></svg></div>${quick}</section>`;
  }

  // ------------------------------------------------------------ home: trading terminal
  const TICKER = ["XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100", "US500", "BTCUSD", "ETHUSD", "SOLUSD", "DOGEUSD", "PEPEUSD", "WTI"];
  function tickerHtml(rows, ts) {
    if (!rows.length) return '<div class="tk-empty small muted">الأسعار المباشرة غير متاحة الآن (مصدر البيانات لا يرد). لن نعرض أسعاراً غير حقيقية.</div>';
    const one = rows.map((x) => `<a class="tk-item" href="#/chart/${esc(x.symbol)}:4h">${badge(x.symbol)}<span class="tk-name">${esc(x.name_ar)}</span>
      <b class="num">${px(x.symbol, x.price)}</b><span class="num ${x.chg >= 0 ? "up" : "down"}">${x.chg >= 0 ? "▲" : "▼"} ${Math.abs(x.chg || 0).toFixed(2)}%</span></a>`).join("");
    const when = ts ? new Date(ts * 1000).toLocaleTimeString("ar-EG-u-nu-latn", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—";
    return `<div class="ticker-track">${one}${one}</div><div class="tk-time small muted">● مباشر · آخر تحديث ${when}</div>`;
  }
  function tickerStrip(weather) {
    // first paint from the last scan, then live quotes replace it within seconds
    const rows = TICKER.map((sym) => (weather || []).find((x) => x.symbol === sym)).filter((x) => x && x.price != null)
      .map((x) => ({ symbol: x.symbol, name_ar: x.name_ar, price: x.price, chg: x.change_pct || 0 }));
    return `<div class="ticker" id="tkr" aria-label="أسعار مباشرة">${tickerHtml(rows, null)}</div>`;
  }
  async function fillTicker() {
    const el = $("#tkr"); if (!el) return false;
    try {
      const q = await api("/api/quotes");
      const now = Date.now() / 1000;
      const rows = TICKER.filter((s) => q[s] && q[s].price != null && (q[s].age == null || q[s].age < 900))
        .map((s) => ({ symbol: s, name_ar: (state.instruments[s] || {}).name_ar || s, price: q[s].price, chg: q[s].chg != null ? q[s].chg : (q[s].change_pct || 0) }));
      const ts = Math.max(0, ...TICKER.filter((s) => q[s]).map((s) => q[s].ts || (now - (q[s].age || 0))));
      if (rows.length) el.innerHTML = tickerHtml(rows, ts || now);
      else if (!el.querySelector(".tk-item")) el.innerHTML = tickerHtml([], null);
    } catch (_) { if (!el.querySelector(".tk-item")) el.innerHTML = tickerHtml([], null); }
    return true;
  }
  function startTicker() {
    fillTicker();
    clearInterval(startTicker._t);
    startTicker._t = setInterval(async () => { if (!(await fillTicker())) clearInterval(startTicker._t); }, 20000);
  }
  function levelRows(sg) {
    const tp1 = sg.tp1 != null ? sg.tp1 : sg.entry + 0.5 * (sg.target - sg.entry), tp2 = sg.tp2 != null ? sg.tp2 : sg.target;
    const risk = Math.abs(sg.entry - sg.stop) || 1;
    const r = (v) => ((v - sg.entry) * sg.direction / risk);
    return `<table class="lv-table"><tr class="t2"><th>TP2</th><td class="num">${px(sg.symbol, tp2)}</td><td class="num up">${sgn(r(tp2), 1)}R</td></tr>
      <tr class="t1"><th>TP1</th><td class="num">${px(sg.symbol, tp1)}</td><td class="num up">${sgn(r(tp1), 1)}R</td></tr>
      <tr class="en"><th>Entry</th><td class="num">${px(sg.symbol, sg.entry_zone ? sg.entry_zone[0] : sg.entry)} – ${px(sg.symbol, sg.entry_zone ? sg.entry_zone[1] : sg.entry)}</td><td class="num">0R</td></tr>
      <tr class="sl"><th>SL</th><td class="num">${px(sg.symbol, sg.stop)}</td><td class="num down">−1R</td></tr></table>`;
  }
  async function miniChart(el, sg) {
    try {
      const d = await api(`/api/chart/${sg.symbol}/${sg.timeframe}`);
      if (!el.isConnected) el = document.getElementById("mini");  // the page was redrawn meanwhile
      if (!el || el.querySelector("canvas")) return;
      const ch = LightweightCharts.createChart(el, {
        layout: { background: { color: "transparent" }, textColor: cssVar("--text-3"), fontFamily: "Space Grotesk, Tajawal, sans-serif", fontSize: 11 },
        grid: { vertLines: { visible: false }, horzLines: { color: cssVar("--line") } },
        rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false, timeVisible: true },
        crosshair: { mode: 0 }, handleScroll: false, handleScale: false,
      });
      const cs = ch.addCandlestickSeries({ upColor: cssVar("--up"), downColor: cssVar("--down"), wickUpColor: cssVar("--up"), wickDownColor: cssVar("--down"), borderVisible: false });
      const dp = dec(sg.symbol);
      cs.applyOptions({ priceFormat: { type: "price", precision: dp, minMove: Math.pow(10, -dp) } });
      cs.setData(d.candles.slice(-120));
      const line = (price, color, title, style = 0) => cs.createPriceLine({ price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title });
      const tp1 = sg.tp1 != null ? sg.tp1 : sg.entry + 0.5 * (sg.target - sg.entry);
      line(sg.entry, cssVar("--brand"), "Entry"); line(sg.stop, cssVar("--down"), "SL", 2);
      line(tp1, cssVar("--up"), "TP1", 2); line(sg.tp2 != null ? sg.tp2 : sg.target, cssVar("--up"), "TP2");
      ch.timeScale().fitContent();
      state.charts.push(ch);
      const ro = new ResizeObserver(() => { if (!el.isConnected) return ro.disconnect(); try { ch.applyOptions({ width: el.clientWidth, height: el.clientHeight }); } catch (_) { ro.disconnect(); } });
      ro.observe(el);
    } catch (_) { el.innerHTML = '<p class="muted small">تعذّر تحميل الرسم الآن.</p>'; }
  }
  const qBadge = (q) => q ? `<span class="q-badge q-${q.score >= 80 ? "a" : q.score >= 65 ? "b" : q.score >= 50 ? "c" : "d"}" title="جودة ${esc(q.band)}"><b class="num">${q.score}</b>/100</span>` : "";
  function signalsTable(rows, closed) {
    if (!rows.length) return `<div class="empty-row">${closed ? "لا نتائج بعد. أول النتائج تظهر عند إغلاق الإشارات." : "لا توجد إشارة نشطة. الماسح يعمل، وسيصلك تنبيه بصوت فور ظهور فرصة تجتاز كل الفحوص."}</div>`;
    return `<table class="sig-table"><thead><tr><th>السوق</th><th>الاتجاه</th><th>Entry</th><th>SL</th><th>TP1</th><th>TP2</th><th>R:R</th><th>الجودة</th><th>الإطار</th><th>${closed ? "النتيجة" : "منذ"}</th></tr></thead><tbody>
      ${rows.map((sg) => { const tp1 = sg.tp1 != null ? sg.tp1 : sg.entry + 0.5 * (sg.target - sg.entry); return `<tr class="click" data-sig="${esc(sg.id)}" tabindex="0">
        <td><span class="cell-sym">${badge(sg.symbol)}<b>${esc(sg.name_ar)}</b></span></td>
        <td><span class="dir-pill ${sg.direction === 1 ? "buy" : "sell"}">${sg.direction === 1 ? "BUY" : "SELL"}</span></td>
        <td class="num">${px(sg.symbol, sg.entry)}</td><td class="num down">${px(sg.symbol, sg.stop)}</td><td class="num up">${px(sg.symbol, tp1)}</td>
        <td class="num up">${px(sg.symbol, sg.tp2 != null ? sg.tp2 : sg.target)}</td><td class="num">${sg.rr < 1 && !closed ? `<span class="tag down" title="صدرت قبل قاعدة: الربح لا يقل عن الخسارة. لا تدخلها">1:${sg.rr} قديمة</span>` : `1:${sg.rr}`}</td><td>${qBadge(sg.quality)}</td><td class="num">${esc(sg.timeframe)}</td>
        <td>${closed && sg.status !== "ACTIVE" ? `<span class="tag ${sg.outcome === "win" ? "up" : "down"}">${sg.outcome === "win" ? "ربح" : "خسارة"} <span class="num">${sgn(sg.r_result)}R</span></span>` : `<span class="muted small">${ago(sg.published_at)}</span>`}</td></tr>`; }).join("")}
      </tbody></table>`;
  }

  // one-tap controls on the home screen: every main switch as an icon (works from the phone, laptop on or off)
  function quickControls(s) {
    if (!s) return "";
    const items = [["scanner_on", null, "power", "الماسح"], ["groups", "gold", "radar", "الذهب"], ["groups", "forex", "radar", "الفوركس"],
      ["groups", "crypto", "radar", "الكريبتو"], ["groups", "meme", "bolt", "الميم"], ["groups", "indices", "chart", "المؤشرات"],
      ["styles", "scalp", "bolt", "سكالبينج"], ["styles", "day", "clock", "يومي"], ["styles", "swing", "calendar", "سوينج"],
      ["sound", null, "volume", "الصوت"], ["quiet", "on", "bell", "هدوء ليلي"], ["confirm_entry", null, "target", "شمعة تأكيد"]];
    const val = (k, sub) => sub ? !!((s[k] || {})[sub]) : s[k] !== false && !!s[k];
    return `<div class="qc">${items.map(([k, sub, i, t]) => { const on = val(k, sub);
      return `<button class="qc-b ${on ? "on" : ""}" data-qk="${k}" data-qs="${sub || ""}" title="${t}">${ic(i === "power" ? "bolt" : i, 18)}<span>${t}</span></button>`; }).join("")}</div>`;
  }
  document.addEventListener("click", async (e) => {
    const b = e.target.closest && e.target.closest(".qc-b");
    if (!b) return;
    const k = b.dataset.qk, sub = b.dataset.qs, on = !b.classList.contains("on");
    b.classList.toggle("on", on);
    try { await saveSettings(sub ? { [k]: { [sub]: on } } : { [k]: on }); toast(`${b.title}: ${on ? "تشغيل" : "إيقاف"}`); }
    catch (err) { b.classList.toggle("on", !on); toast(err.message, 5000); }
  });

  VIEWS.home = async (v) => {
    const o = await api("/api/overview");
    try { state.prices = await api("/api/prices"); } catch (_) {}
    state.now = o.now;
    const tr = o.track_record, pa = o.paper, acc = pa.account, c = o.weather_counts;
    const nn = (o.next_news || []).filter((e) => e.minutes > -30);
    const near = nn.filter((e) => e.minutes <= 120);
    const off = (state.settings || {}).scanner_on === false;
    const rank = (x) => ({ A: 3, B: 2, C: 1 }[x.grade] || 0) + (x.score || 0);
    const best = [...o.active].filter((x) => x.rr >= 3).sort((a, b) => rank(b) - rank(a))[0];
    try { state.settings = (await api("/api/settings")).settings; } catch (_) {}
    let probs = [];
    try { probs = (await api("/api/problems")).problems; } catch (_) {}
    v.innerHTML = `${probs.map((p) => `<div class="banner bad">${ic("alert", 16)}<span><b>${esc(p.title)}</b> ${esc(p.body)}</span></div>`).join("")}${quickControls(state.settings)}${tickerStrip(o.weather)}
      ${near.length ? `<div class="banner warn">${ic("alert", 16)}<span><b>خبر قوي قريب:</b> ${near.map((e) => `«${esc(e.title_ar)}» (${esc(e.currency_ar)}) ${e.minutes >= 0 ? "بعد " + e.minutes + " د" : "صدر قبل " + -e.minutes + " د"}`).join("، ")}. التوصيات متوقفة على الأسواق المتأثرة.</span></div>` : ""}
      <div class="term">
        <section class="term-main panel">
          ${best ? `<header class="tm-head"><div><span class="eyebrow">القرار التالي${o.active.length > 1 ? ` · الأقوى من ${o.active.length}` : ""}</span>
              <h2>${badge(best.symbol)} ${esc(best.name_ar)} <span class="dir-pill ${best.direction === 1 ? "buy" : "sell"}">${best.direction === 1 ? "BUY" : "SELL"}</span></h2>
              <p class="muted">${esc(best.strategy_ar)}، إطار ${esc(best.timeframe)}، الدرجة ${esc(best.grade)} ${qBadge(best.quality)}</p></div>${hallmark(best, 70)}</header>
            <div class="tm-body"><div class="mini-chart" id="mini"></div><div class="tm-side">${levelRows(best)}
              <button class="btn primary big w100" data-sig="${esc(best.id)}">${ic("target", 16)} افتح بطاقة الصفقة</button></div></div>`
          : `<header class="tm-head"><div><span class="eyebrow">القرار التالي</span><h2>${off ? "الماسح متوقف" : "لا صفقة الآن"}</h2>
              <p class="muted">${off ? "شغّله من «التشغيل والتنبيهات»." : "لا توجد فرصة اجتازت كل الفحوص في هذه اللحظة. الماسح يعمل كل 5 دقائق، وسيصلك تنبيه بصوت فور ظهور إشارة."} <a href="#/notrade">لماذا لا صفقة؟</a></p></div></header>
            <div class="quick">${["gold", "forex", "crypto", "meme"].map((g) => `<a href="#/watch/${g}">${ic("radar", 16)} ${{ gold: "رصد الذهب", forex: "الفوركس", crypto: "الكريبتو", meme: "الميم" }[g]}</a>`).join("")}</div>`}
        </section>
        <aside class="term-side">
          <div class="stat-grid">
            <div><span>الماسح</span><b class="${off ? "down" : "up"}">${off ? "متوقف" : "يعمل"}</b><small>كل 5 دقائق</small></div>
            <div><span>استراتيجيات مُثبتة</span><b class="num">${o.validated}</b><small>بعد التكاليف</small></div>
            <div><span>السجل المختوم</span><b class="num">${tr.n ? pct(tr.win_rate) : "—"}</b><small>${tr.n} مغلقة، ${sgn(tr.total_r)}R</small></div>
            <div><span>حسابي التجريبي</span><b class="num">$${fx(acc.balance, 0)}</b><small class="${acc.balance >= acc.start_balance ? "up" : "down"}">${sgn((acc.balance / acc.start_balance - 1) * 100)}%</small></div>
          </div>
          <div class="panel pulse" id="riskNow"><h3>${ic("shield", 15)} مخاطرك الآن</h3><p class="muted small">…</p></div>
          <div class="panel pulse"><h3>نبض السوق (4 ساعات)</h3>
            <div class="pulse-bar"><i class="g" style="flex:${c.good || 0.0001}"></i><i class="c" style="flex:${c.caution || 0.0001}"></i><i class="b" style="flex:${c.bad || 0.0001}"></i></div>
            <div class="pulse-legend"><span><i class="g"></i>مناسب ${c.good}</span><span><i class="c"></i>حذر ${c.caution}</span><span><i class="b"></i>غير مناسب ${c.bad}</span></div>
            ${nn.length ? `<p class="small muted">${ic("calendar", 14)} الخبر القادم: «${esc(nn[0].title_ar)}» بعد ${fmtMin(nn[0].minutes)}</p>` : ""}</div>
        </aside>
      </div>
      <section class="panel mt pad0"><header class="tbl-head"><h2>${ic("bolt")} الإشارات النشطة</h2><a href="#/signals">كل الإشارات</a></header>${signalsTable(o.active, false)}</section>
      <section class="panel mt pad0"><header class="tbl-head"><h2>${ic("chain")} آخر النتائج المختومة</h2><a href="#/ledger">السجل المختوم</a></header>${signalsTable(o.recent_closed, true)}</section>`;
    startTicker();
    bindSignalClicks(v);
    if (best) {
      miniChart($("#mini"), best);
      // self-heal: if the page was redrawn while the chart loaded, draw it again
      setTimeout(() => { const m = $("#mini"); if (m && !m.querySelector("canvas")) miniChart(m, best); }, 2500);
    }
    api("/api/riskstate").then((r) => {
      const el = $("#riskNow"); if (!el) return;
      const LEG = { USD: "الدولار", EUR: "اليورو", GBP: "الباوند", JPY: "الين", XAU: "الذهب", XAG: "الفضة", CRYPTO: "الكريبتو", "US-EQ": "الأسهم الأمريكية", "EU-EQ": "الأسهم الأوروبية" };
      const bar = (val, max) => `<div class="meter"><i class="${val / max >= 0.8 ? "lo" : "hi"}" style="width:${Math.min(100, (val / max) * 100)}%;${val / max >= 0.8 ? "background:var(--down)" : ""}"></i></div>`;
      el.innerHTML = `<h3>${ic("shield", 15)} مخاطرك الآن</h3>
        <div class="rk"><span>مخاطرة الصفقات المفتوحة</span><b class="num">${r.open_risk_pct}% / ${r.max_open_risk_pct}%</b></div>${bar(r.open_risk_pct, r.max_open_risk_pct)}
        <div class="rk"><span>خسارة اليوم</span><b class="num ${r.daily_blocked ? "down" : ""}">${r.day_loss_pct}% / ${r.daily_limit_pct}%</b></div>${bar(r.day_loss_pct, r.daily_limit_pct)}
        <div class="rk"><span>توصيات مفتوحة</span><b class="num">${r.active_signals} / ${r.max_active}</b></div>
        ${r.exposure.length ? `<div class="legs">${r.exposure.map((x) => `<span class="tag ${x.net > 0 ? "up" : "down"}">${x.net > 0 ? "▲" : "▼"} ${esc(LEG[x.leg] || x.leg)} ×${Math.abs(x.net)}</span>`).join("")}</div>` : ""}
        ${r.daily_blocked ? '<p class="small down">وصلت حد الخسارة اليومي: لا صفقات جديدة اليوم.</p>' : ""}`;
    }).catch(() => {});
  };

  const GROUP_HINT = {
    gold: "الذهب والفضة: أكثر سوقين يتأثران بأخبار الدولار.",
    forex: "أزواج العملات الرئيسية والتقاطعية.",
    crypto: "العملات المشفرة الكبيرة، تعمل 24 ساعة.",
    meme: "أكثر الأسواق عشوائية. توقع إشارات أقل، وخاطر بحجم أصغر.",
    indices: "المؤشرات الأمريكية والأوروبية وأشهر الأسهم.",
    all: "كل الأسواق مرتبة من الأجهز إلى الأضعف.",
  };
  VIEWS.watch = async (v, arg) => {
    const groups = await api("/api/watch/groups");
    let g = arg || localStorage.getItem("aurivex-watch") || "gold";
    if (!groups.find((x) => x.id === g)) g = "gold";
    const draw = async () => {
      localStorage.setItem("aurivex-watch", g);
      v.innerHTML = `<div class="watch-pick" role="tablist">${groups.map((x) => `<button role="tab" aria-selected="${x.id === g}" data-g="${x.id}" class="${x.id === g ? "on" : ""}">${esc(x.name_ar)}<span class="num">${x.count}</span></button>`).join("")}</div>
        <p class="muted watch-hint">${esc(GROUP_HINT[g] || "")}</p><div id="wl"><div class="empty">جارٍ الرصد…</div></div>`;
      v.querySelectorAll("[data-g]").forEach((b) => b.onclick = () => { g = b.dataset.g; history.replaceState(null, "", "#/watch/" + g); draw(); });
      const d = await api("/api/watch?group=" + g);
      state.now = d.now;
      const wl = $("#wl");
      if (!wl) return;
      const ready = d.items.filter((x) => x.status && x.status !== "unknown");
      if (!ready.length) { wl.innerHTML = '<div class="card empty"><b>المحرك يجهّز بيانات هذه الأسواق</b>أول رصد يستغرق دقيقة أو اثنتين بعد تشغيل التطبيق. ستتحدث الصفحة وحدها.</div>'; return; }
      const nSig = d.items.reduce((a, x) => a + x.signals.length, 0);
      wl.innerHTML = `<div class="watch-sum"><span>${nSig ? `إشارات معتمدة الآن في ${esc(d.name_ar)}: <b class="up num">${nSig}</b>. اضغط الإشارة لتفاصيلها.` : `لا توجد إشارة معتمدة الآن في ${esc(d.name_ar)}. الترتيب أدناه يقول أين تنظر أولاً، وليس صفقات.`}</span>${d.updated ? `<span class="faint small">تحديث ${ago(d.updated)}</span>` : ""}</div>
        <ol class="watch-list">${d.items.map((x, i) => watchRow(x, i)).join("")}</ol>
        <p class="small muted mt">الجاهزية من 10 تجمع: حالة السوق، واتفاق الإطارين، وقوة الاتجاه، وعدد الاستراتيجيات المُثبتة، والإشارات النشطة. تحليل آلي وليس نصيحة استثمارية.</p>`;
      bindSignalClicks(wl);
      wl.querySelectorAll("[data-open]").forEach((b) => b.onclick = (e) => { e.stopPropagation(); location.hash = "#/chart/" + b.dataset.open + ":4h"; });
    };
    await draw();
    const t = setInterval(() => { if (!location.hash.startsWith("#/watch")) return clearInterval(t); if ($("#wl")) draw().catch(() => {}); }, 90000);
  };
  function watchRow(x, i) {
    const bias = x.bias === 1 ? '<span class="tag up">ميل للشراء</span>' : x.bias === -1 ? '<span class="tag down">ميل للبيع</span>' : '<span class="tag">بلا ميل</span>';
    const r = x.readiness || 0;
    return `<li class="wrow ${x.signals.length ? "has-sig" : ""}">
      <div class="wrow-main">
        <div class="wrank num">${i + 1}</div>
        <div class="wname">${badge(x.symbol)}<b>${esc(x.name_ar)}</b><span class="faint num small">${esc(x.symbol)}</span></div>
        <div class="wpx"><span class="num">${x.price != null ? px(x.symbol, x.price) : "—"}</span><span class="num small ${x.change_pct >= 0 ? "up" : "down"}">${x.change_pct != null ? sgn(x.change_pct) + "%" : ""}</span></div>
        <div class="wready" aria-label="الجاهزية ${r} من 10"><div class="meter"><i style="width:${r * 10}%" class="${r >= 7 ? "hi" : r >= 4 ? "mid" : "lo"}"></i></div><span class="num">${fx(r, 1)}<small>/10</small></span></div>
        <div class="wtags"><span class="status-dot s-${esc(x.status)}"></span>${esc(x.label || "")} ${bias}</div>
        <button class="btn sm" data-open="${esc(x.symbol)}">الرسم</button>
      </div>
      <ul class="why">${(x.why || []).slice(0, 4).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
      ${x.validated.length ? `<div class="wval">${x.validated.slice(0, 4).map((s) => `<span class="chip"><span class="grade ${esc(s.grade)}">${esc(s.grade)}</span>${esc(s.strategy_ar)} · ${esc(s.tf)} · فوز ${pct(s.win_rate)} في ${s.n}</span>`).join("")}</div>` : ""}
      ${x.signals.map((s) => `<div class="wsig" data-sig="${esc(s.id)}">${dirTag(s.direction)}<span class="muted small">${esc(s.timeframe)} · ${esc(s.strategy_ar)}</span>
        <span>دخول <b class="num">${px(s.symbol, s.entry)}</b></span><span>وقف <b class="num down">${px(s.symbol, s.stop)}</b></span><span>هدف <b class="num up">${px(s.symbol, s.target)}</b></span>${tmBar(s.timemachine, true)}</div>`).join("")}
    </li>`;
  }

  VIEWS.health = async (v) => {
    const h = await api("/api/health");
    const dot = (st) => `<span class="status-dot s-${st === "ok" ? "good" : st === "down" ? "bad" : "caution"}"></span>`;
    const row = (st, name, detail) => `<div class="hrow">${dot(st)}<b>${name}</b><span class="muted">${detail}</span></div>`;
    const e = h.engine;
    v.innerHTML = `<div class="grid g2">
      <section class="panel"><h2>${ic("radar")} مصادر البيانات</h2>
        ${h.sources.map((x) => row(x.status, esc(x.name), x.status === "ok" ? `آخر نجاح ${ago(x.last_ok)}` : x.status === "down" ? `متعطل (${esc(x.error)}). Aurivex يوقف الإشارات على هذه الأسواق بدل أن يخمّن.` : "لم يُستخدم بعد")).join("")}
        ${row(h.calendar.events ? "ok" : "idle", "التقويم الاقتصادي", `${h.calendar.events} حدث قادم`)}</section>
      <section class="panel"><h2>${ic("power")} المحرك</h2>
        ${row(e.standby ? "idle" : e.stale ? "down" : e.last_cycle ? "ok" : "idle", "الماسح", e.standby ? "في الانتظار (جهاز آخر يعمل)" : e.last_cycle ? `آخر مسح ${ago(e.last_cycle)}، مدته ${e.duration ?? "—"} ث${e.stale ? "، متأخر!" : ""}` : "أول مسح يجري")}
        ${row(h.ledger.ok ? "ok" : "down", "السجل المختوم", h.ledger.ok ? `سليم، ${h.ledger.entries} قيد` : "تالف!")}
        ${row("ok", "مراقب السعر", `${h.pricewatch.tracked} سوق تحت المراقبة الآن`)}
        ${(e.errors || []).length ? `<p class="small down">${e.errors.map(esc).join("<br>")}</p>` : ""}</section>
      <section class="panel"><h2>${ic("bell")} الإرسال</h2>
        ${row(h.telegram.configured && h.telegram.phones ? "ok" : "idle", "تيليجرام", h.telegram.configured ? `${h.telegram.phones} جوال مرتبط` : "غير مربوط بعد")}
        ${row("ok", "تنبيهات التطبيق", "صوت وبطاقة داخل التطبيق، وإشعار النظام عند تصغيره")}
        ${row(h.tunnel.url ? "ok" : "idle", "رابط الجوال", h.tunnel.url ? esc(h.tunnel.url) : "غير مفعّل")}</section>
      <section class="panel"><h2>${ic("shield")} قواعد الأمان</h2><ul class="steps-mini">
        <li>بيانات قديمة أو ناقصة: لا إشارة (وكيل البيانات إلزامي).</li><li>خبر قوي: لا دخول من ساعة قبله حتى 30 دقيقة بعده.</li>
        <li>الخسارة المحتملة أكبر من الربح: لا إشارة.</li><li>لا أفضلية واضحة فوق حركة السوق: لا إشارة.</li>
        <li>توصية واحدة لكل سوق واتجاه في الوقت نفسه، ولكل توصية صلاحية تنتهي.</li><li>كل رفض يُحفظ مع سببه في «لماذا لا صفقة؟».</li></ul></section>
    </div>`;
  };

  VIEWS.more = async (v) => {
    let html = "";
    PAGES.filter((p) => !p.hidden).forEach((p) => {
      html += p.group ? `${html ? "</div>" : ""}<h2 class="mt">${p.group}</h2><div class="more-grid">` : `<a href="#/${p.id}" class="more-item">${ic(p.ic, 20)}<span>${p.t}</span></a>`;
    });
    v.innerHTML = html + "</div>";
  };

  VIEWS.guide = async (v) => {
    const steps = [
      ["افتح التطبيق", "من اختصار «Aurivex» على سطح المكتب. يفتح في نافذته الخاصة ويعمل على جهازك فقط. إغلاق النافذة يوقف المحرك والمسح."],
      ["شغّل الماسح واختر الأسواق", "من «التشغيل والتنبيهات»: الزر الكبير يشغّل الماسح أو يوقفه، والمفاتيح تختار الأسواق (الذهب، الفوركس، الكريبتو، الميم) والاستراتيجيات وأنواع التنبيه. حالة الماسح تظهر دائماً أعلى الشاشة."],
      ["اختر ما تريد رصده", "من «رصد الأسواق» اضغط الذهب أو الفوركس أو الكريبتو أو الميم. الأسواق تظهر مرتبة حسب الجاهزية من 10، ومع كل سوق سبب ظهوره بالعربية."],
      ["اقرأ الإشارة المعتمدة", "تظهر الإشارة فقط إذا اجتازت استراتيجيتها المختبر بعد التكاليف، ووافق عليها 65% أو أكثر من الوكلاء الاثني عشر. اضغطها لترى الدخول والوقف والهدف وسبب كل وكيل."],
      ["انظر إلى آلة الزمن", "الشريط الأخضر هو نسبة المرات التي يُضرب فيها الهدف قبل الوقف في 5,000 إعادة تشغيل لحركة السوق المعتادة، وهذه «نسبة الأساس». الخط العمودي هو نقطة التعادل. الفرق بين نسبة فوز الاستراتيجية التاريخية ونسبة الأساس هو أفضليتها: كلما كبر كانت الإشارة أقوى."],
      ["جرّب تجريبياً أولاً", "زر «نفّذ تجريبياً» يفتح الصفقة في حسابك التجريبي ويتابعها وحده. لا يوجد مال حقيقي هنا."],
      ["أضف حساباتك", "من «الحسابات» اضغط «+ إضافة حساب»: اختر السوق ثم المنصة. ابدأ بـ «حساب تجريبي داخلي» (بلا مفاتيح)، ثم Binance أو Bybit Testnet بمفاتيح من موقع الاختبار. فعّل «تنفيذ تلقائي (تجريبي)» ليفتح Aurivex الصفقات بنفسه في السحابة، ويصلك إشعار بكل صفقة."],
      ["التداول الحقيقي بقرارك وحدك", "مطفأ دائماً حتى تفعّله أنت من أعلى صفحة «الحسابات» بكتابة جملة التأكيد. الحد 1% لكل صفقة وصفقتان مفتوحتان، ولا يُقبل أي مفتاح فيه صلاحية سحب. الإيقاف بضغطة واحدة من أي مكان."],
      ["احكم بالأرقام", "السجل المختوم يحفظ كل إشارة قبل نتيجتها. الشرط المتفق عليه قبل أي حساب حقيقي: 100 إشارة مغلقة أو أكثر بتوقع موجب بعد التكاليف. القرار بعدها لك."],
      ["سجّل صفقاتك الحقيقية", "إذا نفّذت بيدك عند وسيطك، سجّلها في «سجل صفقاتي الحقيقية» ليكشف لك الأخطاء المتكررة."],
    ];
    v.innerHTML = `<div class="guide">
      <p class="lead">Aurivex يرصد الأسواق ويختبر الاستراتيجيات ويشرح لك كل إشارة، ويستطيع تنفيذ الصفقات على حساباتك التجريبية من السحابة. الهاتف هو لوحة التحكم الكاملة، والكمبيوتر اختياري. التداول الحقيقي لا يعمل إلا إذا فعّلته أنت.</p>
      <ol class="steps">${steps.map(([t, d]) => `<li><b>${t}</b><p>${d}</p></li>`).join("")}</ol>
      <div class="grid g2 mt">
        <div class="card"><h3>معاني الألوان</h3><p><span class="status-dot s-good"></span> مناسب: اتجاه واضح وبيانات سليمة.</p><p><span class="status-dot s-caution"></span> حذر: لا اتجاه واضح أو خبر قريب.</p><p><span class="status-dot s-bad"></span> غير مناسب: تقلب حاد أو خبر قوي الآن.</p><p><span class="status-dot s-closed"></span> مغلق: السوق مغلق أو البيانات قديمة.</p></div>
        <div class="card"><h3>عن نسبة الـ 80%</h3><p>هي هدف بحثي وليست وعداً. نسبة فوز عالية بأهداف صغيرة قد تخسر مالاً. الأهم هو التوقع الموجب بعد التكاليف، وهذا ما يقيسه المختبر والسجل المختوم.</p><p class="muted small">عملات الميم أكثر الأسواق عشوائية، فتوقع أن تكون أضعفها دقة.</p></div>
      </div>
      <div class="card mt"><h3>لصديقك</h3><p>ينسخ مجلد <span class="num">04-engineering</span> كاملاً إلى جهازه، ثم يضغط بالزر الأيمن على <span class="num">install-desktop.ps1</span> ويختار «Run with PowerShell». يُنشأ له اختصار على سطح المكتب، وتكون بياناته وحسابه التجريبي منفصلة عن بياناتك.</p>
      <h3>التنبيهات على جوالك وجوال صديقك</h3><p>من صفحة «التشغيل والتنبيهات»: الصق رمز بوت تيليجرام، ثم أرسل رمز الربط من كل جوال. تصلك كل إشارة بتفاصيلها، ثم «استعد» عندما يقترب السعر من الدخول، ثم «ادخل الآن» عندما يصل، وكلها بصوت. ومن الجوال أرسل للبوت: الذهب أو الميم أو إشارات أو تقرير أو إيقاف أو تشغيل.</p>
      <p class="muted small">التنبيهات تعمل من السحابة كل 5 دقائق، والكمبيوتر شغّال أو مطفأ.</p></div>
      <div class="notice warn mt small">تحليل آلي وليس نصيحة استثمارية. الأداء السابق لا يضمن النتائج. لا تخاطر بمال لا تتحمل خسارته.</div></div>`;
  };

  const sw = (id, on, label, hint) => `<label class="sw-row"><span class="sw-text"><b>${label}</b>${hint ? `<span>${hint}</span>` : ""}</span>
    <button type="button" role="switch" aria-checked="${on}" class="sw ${on ? "on" : ""}" data-sw="${id}"><i></i></button></label>`;
  async function saveSettings(patch) {
    const r = await api("/api/settings", { method: "POST", body: patch });
    state.settings = r.settings; scannerPill(); return r.settings;
  }
  function bindSwitches(root, onChange) {
    root.querySelectorAll("[data-sw]").forEach((b) => b.onclick = async () => {
      const on = b.getAttribute("aria-checked") !== "true";
      b.setAttribute("aria-checked", on); b.classList.toggle("on", on);
      try { await onChange(b.dataset.sw, on); } catch (e) { toast(e.message); b.setAttribute("aria-checked", !on); b.classList.toggle("on", !on); }
    });
  }

  VIEWS.control = async (v) => {
    const P = window.AurivexPhone;
    const [d, tg, ph, ch] = await Promise.all([api("/api/settings"), api("/api/telegram").catch(() => ({ chats: [] })),
      api("/api/phone").catch(() => ({ urls: [], tunnel: {} })), api("/api/cloudhost").catch(() => ({}))]);
    const s = d.settings; state.settings = s;
    const notifOk = "Notification" in window && Notification.permission === "granted";
    v.innerHTML = `<div class="control">
      <section class="panel hero-switch ${s.scanner_on ? "is-on" : ""}">
        <div class="hs-ic">${ic("power", 30)}</div>
        <div class="hs-text"><h2>${s.scanner_on ? "الماسح يعمل" : "الماسح متوقف"}</h2>
          <p class="muted">${s.scanner_on ? "يمسح الأسواق المفعّلة كل 5 دقائق، ويراقب سعر كل إشارة كل 20 ثانية لينبهك قبل الدخول." : "لن تصدر إشارات جديدة. الإشارات القائمة تبقى تحت المتابعة حتى تُغلق."}</p></div>
        <button class="btn ${s.scanner_on ? "" : "primary"} big" id="scanToggle">${ic(s.scanner_on ? "x" : "power", 16)} ${s.scanner_on ? "إيقاف الماسح" : "تشغيل الماسح"}</button>
      </section>

      <section class="panel mt"><h2>${ic("target")} أسلوب التداول</h2>
        <p class="muted small">اختر الأساليب التي تريد توصياتها. الذهب يعمل على الثلاثة معاً، وعملات الميم على السكالبينج والمضاربة اليومية.</p>
        <div class="grid g3">${Object.entries({ scalp: ["سكالبينج", "5 و15 دقيقة: دخول وخروج سريع"], day: ["مضاربة يومية", "15 دقيقة وساعة: صفقات خلال اليوم"], swing: ["سوينج", "4 ساعات ويوم: صفقات لعدة أيام"] })
          .map(([k, [t, h]]) => sw("st:" + k, (s.styles || {})[k] !== false, t, h)).join("")}</div>
        <label class="sw-row"><span class="sw-text"><b>التوصيات القوية فقط</b><span>لا ترسل إلا التوصيات التي تقييم جودتها هذا الحد أو أعلى</span></span>
          <select id="mq" style="width:auto">${[[0, "كل ما يجتاز الفحوص"], [65, "جيدة فأعلى (65+)"], [80, "ممتازة فقط (80+)"]].map(([v2, t]) => `<option value="${v2}" ${(s.min_quality || 0) == v2 ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      </section>

      <div class="grid g2 mt">
        <section class="panel"><h2>${ic("radar")} الأسواق التي يمسحها</h2>
          ${d.groups.map((g) => sw("g:" + g.id, s.groups[g.id], esc(g.name_ar), `${g.count} سوق${g.id === "meme" ? " · سكالبينج سريع على 5 و15 دقيقة" : ""}`)).join("")}
        </section>
        <section class="panel"><h2>${ic("bell")} التنبيهات</h2>
          ${Object.entries(d.alert_kinds).map(([k, t]) => sw("a:" + k, s.alerts[k], esc(t))).join("")}
          ${sw("sound", s.sound, "صوت التنبيه على الكمبيوتر")}
          <label class="sw-row"><span class="sw-text"><b>مسافة «استعد»</b><span>ينبهك عندما يقترب السعر من الدخول بهذا القدر من متوسط الحركة (ATR)</span></span>
            <select id="apr" style="width:auto">${[0.3, 0.6, 1, 1.5].map((x) => `<option value="${x}" ${s.approach_atr == x ? "selected" : ""}>${x} ATR</option>`).join("")}</select></label>
          <div class="row mt"><button class="btn" id="tAlert">${ic("volume", 16)} جرّب التنبيه (هنا وعلى الجوالات)</button>
            <button class="btn" id="nPerm" ${notifOk ? "disabled" : ""}>${ic("bell", 16)} ${notifOk ? "إشعارات الكمبيوتر مفعّلة" : "فعّل إشعارات الكمبيوتر"}</button></div>
        </section>
      </div>

      <section class="panel mt profile" id="profilePanel"><h2>${ic("target")} ملفك كمتداول</h2>
        <p class="muted small">اختر مرة واحدة، فيضبط Aurivex المخاطرة والأسواق والأسلوب لك. ${window.AurivexPhone ? "على الجوال: المخاطرة والأسواق تخص هذا الجوال فقط." : ""}</p>
        <h3>نوع المخاطرة</h3><div class="pf-row" data-pf="risk">${[["safe", "محافظ", "0.5% لكل صفقة · القوية فقط (80+)"], ["balanced", "متوازن", "1% لكل صفقة · جيدة فأعلى (65+)"], ["bold", "جريء", "2% لكل صفقة · كل ما يجتاز الفحوص"]]
          .map(([k, t, h]) => `<button class="pf-b ${(s.profile || {}).risk === k ? "on" : ""}" data-v="${k}"><b>${t}</b><span>${h}</span></button>`).join("")}</div>
        <h3>أسلوبك</h3><div class="pf-row" data-pf="style">${[["scalp", "سكالبينج", "دقائق: 5 و15 دقيقة"], ["day", "مضاربة يومية", "خلال اليوم: 15 دقيقة وساعة"], ["swing", "سوينج", "أيام: 4 ساعات ويوم"]]
          .map(([k, t, h]) => `<button class="pf-b multi ${(s.styles || {})[k] !== false ? "on" : ""}" data-v="${k}"><b>${t}</b><span>${h}</span></button>`).join("")}</div>
        <h3>الأسواق التي تريدها</h3><div class="pf-row" data-pf="markets">${[["gold", "الذهب والمعادن"], ["forex", "الفوركس"], ["crypto", "العملات المشفرة"], ["meme", "عملات الميم"], ["indices", "الاستثمار: مؤشرات وأسهم"]]
          .map(([k, t]) => `<button class="pf-b multi ${(window.AurivexPhone ? (!window.AurivexPhone.groups().length || window.AurivexPhone.groups().includes(k)) : (s.groups || {})[k] !== false) ? "on" : ""}" data-v="${k}"><b>${t}</b></button>`).join("")}</div>
        <h3>خبرتك</h3><div class="pf-row" data-pf="exp">${[["new", "مبتدئ", "شمعة تأكيد + هدوء ليلي + حد خسارة يومي 2%"], ["pro", "متمرس", "تنبيهات أسرع، حد خسارة يومي 4%"]]
          .map(([k, t, h]) => `<button class="pf-b ${(s.profile || {}).exp === k ? "on" : ""}" data-v="${k}"><b>${t}</b><span>${h}</span></button>`).join("")}</div>
        <button class="btn primary mt" id="pfSave">${ic("check", 16)} طبّق ملفي</button>
      </section>

      <section class="panel mt"><h2>${ic("bell")} دقة الدخول والهدوء</h2>
        ${sw("x:confirm_entry", s.confirm_entry !== false, "شمعة تأكيد قبل «ادخل الآن»", "ينتظر شمعة 5 دقائق تُغلق في اتجاه الصفقة داخل منطقة الدخول: دخول أدق وأقل استعجالاً")}
        ${sw("x:risk_by_quality", s.risk_by_quality !== false, "المخاطرة حسب الجودة", "جودة 80+ بنسبتك كاملة، 65+ بثلاثة أرباعها، وأقل من ذلك بنصفها")}
        ${sw("q:on", (s.quiet || {}).on, "ساعات الهدوء ليلاً", "التنبيهات تصل بلا صوت، إلا «ادخل الآن» وتنبيهات الأعطال")}
        <div class="row"><span class="muted small">من الساعة</span><select id="qFrom" style="width:auto">${[...Array(24).keys()].map((h) => `<option ${((s.quiet || {}).from ?? 23) == h ? "selected" : ""}>${h}</option>`).join("")}</select>
          <span class="muted small">إلى</span><select id="qTo" style="width:auto">${[...Array(24).keys()].map((h) => `<option ${((s.quiet || {}).to ?? 7) == h ? "selected" : ""}>${h}</option>`).join("")}</select>
          <span class="muted small">بتوقيت مكة/اليمن (+3)</span></div>
      </section>

      <section class="panel mt"><h2>${ic("shield")} حسابك وحجم الصفقة</h2>
        <p class="muted small">كل إشارة وكل تنبيه يذكر اللوت المناسب لهذا الرصيد ونسبة المخاطرة: إذا ضرب الوقف تخسر هذه النسبة فقط.</p>
        <form id="acctF" class="row"><label style="flex:1;min-width:160px">رصيد الحساب ($)<input name="balance" type="number" min="10" step="10" dir="ltr" value="${s.balance}"></label>
          <label style="flex:1;min-width:160px">المخاطرة لكل صفقة (%)<select name="risk_pct">${[0.25, 0.5, 1, 1.5, 2, 3].map((x) => `<option value="${x}" ${s.risk_pct == x ? "selected" : ""}>${x}%${x === 1 ? " (موصى به)" : x >= 2 ? " (عالية)" : ""}</option>`).join("")}</select></label>
          <label style="flex:1;min-width:160px">حد الخسارة اليومي (%)<input name="daily_loss_pct" type="number" min="0.5" max="20" step="0.5" dir="ltr" value="${s.daily_loss_pct}"></label>
          <label style="flex:1;min-width:160px">أقصى مخاطرة مفتوحة (%)<input name="max_open_risk_pct" type="number" min="0.5" max="20" step="0.5" dir="ltr" value="${s.max_open_risk_pct}"></label>
          <button class="btn primary" style="align-self:end">حفظ الحساب</button></form>
      </section>

      <section class="panel mt"><h2>${ic("bolt")} الاستراتيجيات</h2>
        <p class="muted small">تعمل الاستراتيجية فقط إذا اجتازت المختبر على السوق نفسه. أطفئ ما لا تريده.</p>
        <div class="grid g2">${d.strategies.map((x) => sw("s:" + x.id, s.strategies[x.id], esc(x.name_ar), esc(x.idea_ar))).join("")}</div>
        <label class="sw-row"><span class="sw-text"><b>أقل درجة تُنشر</b><span>A: الأقوى إحصائياً فقط. C: كل ما اجتاز البوابة.</span></span>
          <select id="mg" style="width:auto">${["A", "B", "C"].map((g) => `<option ${s.min_grade === g ? "selected" : ""}>${g}</option>`).join("")}</select></label>
      </section>

      <section class="panel mt app-panel" id="appPanel"></section>

      <section class="panel mt" id="waPanel"></section>

      <section class="panel mt" id="tgPanel"><h2>${ic("phone")} الإشعارات على جوالك وجوال صديقك (تيليجرام)</h2>
        ${tg.configured ? `<p>البوت: <b class="num">@${esc(tg.bot)}</b> ${tg.polling ? '<span class="tag up">متصل</span>' : '<span class="tag warn">يتصل…</span>'}</p>
          <div class="pair"><span class="muted">رمز الربط</span><b class="num">${esc(tg.pair_code || "—")}</b><button class="btn sm" id="newCode">رمز جديد</button></div>
          <ol class="steps-mini"><li>افتح تيليجرام على الجوال وابحث عن <b class="num">@${esc(tg.bot)}</b>.</li><li>اضغط Start ثم أرسل الرمز <b class="num">${esc(tg.pair_code)}</b>.</li><li>صديقك يفعل الشيء نفسه من جواله.</li></ol>
          <h3>الجوالات المرتبطة</h3>${tg.chats.length ? tg.chats.map((c) => `<div class="chat-row"><div class="row spread chat"><span>${ic("phone", 16)} ${esc(c.name)}</span><button class="btn sm" data-rm="${esc(c.id)}">إزالة</button></div>
            <div class="tg-groups"><span class="muted small">يصله:</span>${[["gold", "الذهب"], ["forex", "الفوركس"], ["crypto", "الكريبتو"], ["meme", "الميم"], ["indices", "المؤشرات والأسهم"]].map(([g, t]) =>
              `<label><input type="checkbox" data-tgg="${esc(c.id)}" value="${g}" ${!(c.groups || []).length || c.groups.includes(g) ? "checked" : ""}> ${t}</label>`).join("")}</div></div>`).join("") : '<p class="muted">لا يوجد جوال مرتبط بعد.</p>'}
          <div class="row mt"><button class="btn primary" id="tgTest" ${tg.chats.length ? "" : "disabled"}>${ic("send", 16)} أرسل إشعار تجربة</button></div>
          <p class="small muted mt">من الجوال يمكنك أيضاً أن ترسل للبوت: الذهب، الميم، الفوركس، الكريبتو، إشارات، تقرير، تشغيل، إيقاف.</p>`
        : `<ol class="steps-mini">
            <li>افتح تيليجرام وابحث عن <b class="num">@BotFather</b> (عليه علامة التوثيق الزرقاء).</li>
            <li>أرسل له <b class="num">/newbot</b>، ثم اختر اسماً، ثم اسم مستخدم ينتهي بـ <b class="num">bot</b> مثل <span class="num">amr_aurivex_bot</span>.</li>
            <li>سيرسل لك رمزاً طويلاً يشبه <span class="num">1234567890:AA…</span>. انسخه والصقه هنا:</li></ol>
          <form id="tgForm" class="row"><input name="token" dir="ltr" placeholder="1234567890:AA…" autocomplete="off" style="flex:1;min-width:240px"><button class="btn primary">${ic("check", 16)} اربط البوت</button></form>`}
        <p class="small muted mt">الإشعارات تصل من السحابة كل 5 دقائق، والكمبيوتر شغّال أو مطفأ. البوت خاص بك: لا يستقبل منه إلا من أرسل رمز الربط.</p>
      </section>

      <section class="panel mt" id="cloudPanel"><h2>${ic("power")} يعمل واللابتوب مطفأ (سيرفر Render المجاني)</h2>
        ${ch.configured ? `<p>${ch.live ? '<span class="tag up">يعمل</span>' : '<span class="tag warn">يجهَّز أو يستيقظ…</span>'}
            ${ch.live ? (ch.standby ? " في الانتظار: اللابتوب شغّال الآن فهو الذي يرسل التنبيهات." : " يمسح ويرسل التنبيهات الآن.") : " أول تشغيل يأخذ 3 إلى 5 دقائق."}</p>
          <div class="pair"><span class="muted">رابطك الدائم</span><b class="num" style="font-size:15px;letter-spacing:0">${esc(ch.url || "")}</b><button class="btn sm" id="cpCloud">نسخ</button></div>
          <p class="small muted">افتح هذا الرابط على جوالك وجوال صديقك، وسجّل الدخول بكلمة مرور الجوال، ثم «إضافة إلى الشاشة الرئيسية». الرابط لا يتغير.</p>
          <button class="btn sm" id="cloudUpd">${ic("send", 14)} حدّث السيرفر بآخر نسخة</button>`
        : `<ol class="steps-mini"><li>افتح <b class="num">dashboard.render.com/register</b> وسجّل بزر <b>GitHub</b> (مجاني بلا بطاقة).</li>
            <li>من صورتك أعلى اليمين ← <b>Account Settings</b> ← <b>API Keys</b> ← <b>Create API Key</b>.</li>
            <li>انسخ المفتاح والصقه هنا، ثم اضغط «شغّل السيرفر»:</li></ol>
          <form id="renderForm" class="row"><input name="key" dir="ltr" placeholder="rnd_…" autocomplete="off" style="flex:1;min-width:240px"><button class="btn primary">${ic("power", 16)} شغّل السيرفر</button></form>`}
      </section>

      <section class="panel mt"><h2>${ic("phone")} التطبيق على جوالك من أي مكان</h2>
        ${ph.tunnel.available ? sw("tunnel", ph.tunnel.enabled, "رابط آمن عبر Cloudflare (مجاني)", "يعطيك رابطاً https تفتحه من أي جوال وأي شبكة. الرابط يتغير كل مرة يُفتح فيها Aurivex، ويصلك تلقائياً على تيليجرام.") : '<p class="muted">أداة Cloudflare غير موجودة في مجلد tools.</p>'}
        ${ph.tunnel.enabled ? (ph.tunnel.url ? `<div class="pair"><span class="muted">الرابط</span><b class="num" style="font-size:15px;letter-spacing:0">${esc(ph.tunnel.url)}</b><button class="btn sm" id="cpUrl">نسخ</button></div>
          <ol class="steps-mini"><li>افتح الرابط في Chrome على الجوال.</li><li>سجّل الدخول باسم المستخدم <b class="num">${esc(ph.username)}</b> وكلمة مرور الجوال (أدناه).</li><li>من قائمة Chrome اختر «إضافة إلى الشاشة الرئيسية».</li></ol>` : '<p class="muted">الرابط يُجهَّز الآن… أعد فتح هذه الصفحة بعد 10 ثوانٍ.</p>') : ""}
      </section>

      <section class="panel mt"><h2>${ic("phone")} فتح التطبيق من الجوال على نفس الواي فاي</h2>
        ${sw("lan", ph.lan_enabled, "السماح للجوال على شبكة البيت", "يُطبَّق بعد إغلاق Aurivex وفتحه من جديد. الدخول من الجوال يحتاج كلمة مرور.")}
        ${ph.listening_lan && ph.urls.length ? `<p>افتح على الجوال: ${ph.urls.map((u) => `<b class="num">${esc(u)}</b>`).join(" أو ")}، ثم من قائمة المتصفح «إضافة إلى الشاشة الرئيسية» فيصير أيقونة مثل أي تطبيق.</p>` : ph.lan_enabled ? '<p class="muted">أغلق نافذة Aurivex وافتحها من جديد ليظهر الرابط هنا.</p>' : ""}
        <form id="pwLocal" class="row"><span class="muted">كلمة مرور الجوال لحساب <b class="num">${esc(ph.username)}</b></span><input name="new" type="password" dir="ltr" minlength="8" placeholder="8 أحرف أو أكثر" style="max-width:220px" autocomplete="new-password"><button class="btn sm">حفظ</button></form>
      </section>
    </div>`;

    $("#scanToggle").onclick = async () => { await saveSettings({ scanner_on: !s.scanner_on }); toast(!s.scanner_on ? "شغّلت الماسح" : "أوقفت الماسح"); route(); };
    bindSwitches(v, async (id, on) => {
      const [k, key] = id.split(":");
      if (k === "st") return saveSettings({ styles: { [key]: on } });
      if (id === "sound") return saveSettings({ sound: on });
      if (k === "x") return saveSettings({ [key]: on });
      if (k === "q") return saveSettings({ quiet: { on } });
      if (id === "tunnel") { await api("/api/phone/tunnel", { method: "POST", body: { enabled: on } }); toast(on ? "يُجهَّز الرابط…" : "أُوقف الرابط"); return setTimeout(route, on ? 8000 : 300); }
      if (id === "lan") { await api("/api/phone/lan", { method: "POST", body: { enabled: on } }); return toast("سيُطبَّق عند فتح Aurivex من جديد"); }
      const map = { g: "groups", a: "alerts", s: "strategies" };
      await saveSettings({ [map[k]]: { [key]: on } });
    });
    $("#acctF").onsubmit = async (e) => { e.preventDefault(); const f = new FormData(e.target);
      try { await saveSettings({ balance: parseFloat(f.get("balance")), risk_pct: parseFloat(f.get("risk_pct")), daily_loss_pct: parseFloat(f.get("daily_loss_pct")), max_open_risk_pct: parseFloat(f.get("max_open_risk_pct")) }); toast("حُفظ الحساب"); } catch (err) { toast(err.message); } };
    $("#apr").onchange = (e) => saveSettings({ approach_atr: parseFloat(e.target.value) });
    v.querySelectorAll(".pf-row").forEach((row) => row.querySelectorAll(".pf-b").forEach((b) => b.onclick = () => {
      if (b.classList.contains("multi")) b.classList.toggle("on"); else { row.querySelectorAll(".pf-b").forEach((x) => x.classList.remove("on")); b.classList.add("on"); }
    }));
    $("#pfSave").onclick = async () => {
      const pick = (k) => [...v.querySelectorAll(`[data-pf="${k}"] .pf-b.on`)].map((b) => b.dataset.v);
      const risk = pick("risk")[0] || "balanced", exp = pick("exp")[0] || "new", styles = pick("style"), markets = pick("markets");
      if (!styles.length || !markets.length) return toast("اختر أسلوباً واحداً وسوقاً واحداً على الأقل");
      const R0 = { safe: [0.5, 80], balanced: [1, 65], bold: [2, 0] }[risk];
      const acct = { risk_pct: R0[0], daily_loss_pct: exp === "new" ? 2 : 4, max_open_risk_pct: exp === "new" ? 2 : 5 };
      const common = { min_quality: R0[1], styles: Object.fromEntries(["scalp", "day", "swing"].map((k) => [k, styles.includes(k)])),
        confirm_entry: exp === "new", quiet: { on: exp === "new" } };
      try {
        await saveSettings(acct);
        const friend = window.AurivexPhone && window.AurivexPhone.isOwner && !window.AurivexPhone.isOwner();
        if (window.AurivexPhone) { window.AurivexPhone.setGroups(markets); if (!friend) await saveSettings(common); }
        else await saveSettings({ ...common, groups: Object.fromEntries(["gold", "forex", "crypto", "meme", "indices"].map((k) => [k, markets.includes(k)])) });
        if (!friend) { try { await saveSettings({ profile: { risk, exp } }); } catch (_) {} }
        toast("طُبّق ملفك: " + { safe: "محافظ", balanced: "متوازن", bold: "جريء" }[risk] + "، " + styles.length + " أسلوب، " + markets.length + " أسواق", 4000);
      } catch (err) { toast(err.message, 5000); }
    };
    $("#qFrom").onchange = (e) => saveSettings({ quiet: { from: +e.target.value } });
    $("#qTo").onchange = (e) => saveSettings({ quiet: { to: +e.target.value } });
    v.querySelectorAll("[data-tgg]").forEach((c) => c.onchange = async () => {
      const id = c.dataset.tgg, groups = [...v.querySelectorAll(`[data-tgg="${id}"]:checked`)].map((x) => x.value);
      try { await api("/api/telegram/chat/" + encodeURIComponent(id) + "/groups", { method: "POST", body: { groups } }); toast("حُفظت أسواق هذا الجوال"); } catch (err) { toast(err.message); }
    });
    $("#mg").onchange = (e) => saveSettings({ min_grade: e.target.value });
    $("#mq").onchange = (e) => saveSettings({ min_quality: parseInt(e.target.value, 10) });
    if (P) {
      const box = document.createElement("section");
      box.className = "panel app-panel";
      const up = P.updated();
      box.innerHTML = `<h2>${ic("phone")} هذا الجوال</h2>
        <p>${P.live ? '<b class="up">● متصل مباشرة بالكمبيوتر: التغييرات فورية.</b>' : '<b class="up">● تعمل من السحابة: الشاشات تتجدد كل 5 دقائق تقريباً، والأسعار والشارت مباشرة، وكل تغيير ترسله يُطبَّق في السحابة خلال 5 دقائق. لا تحتاج الكمبيوتر.</b>'}</p>
        <p class="muted small">آخر تحديث وصل: <b>${up ? ago(up) : "—"}</b>. آخر فحص للجديد: <b>${P.diag().check ? ago(P.diag().check) : "—"}</b>.
          إذن الإشعارات: <b class="${P.diag().perm === "granted" ? "up" : "down"}">${P.diag().perm === "granted" ? "مسموح ✓" : "غير مسموح: افتح إعدادات الجوال ← التطبيقات ← Aurivex ← الإشعارات ← سماح"}</b></p>
        <div class="row"><button class="btn primary" id="phTest">${ic("volume", 16)} جرّب إشعار Aurivex</button>
          <button class="btn" id="phRefresh">${ic("radar", 16)} حدّث الآن</button><button class="btn" id="phUnpair">فك الربط</button></div>
        <div class="tg-groups"><span class="muted small">إشعارات هذا الجوال:</span>${[["gold", "الذهب"], ["forex", "الفوركس"], ["crypto", "الكريبتو"], ["meme", "الميم"], ["indices", "المؤشرات والأسهم"]].map(([g, t]) =>
          `<label><input type="checkbox" data-phg value="${g}" ${!P.groups().length || P.groups().includes(g) ? "checked" : ""}> ${t}</label>`).join("")}</div>
        <label class="sw-row"><span class="sw-text"><b>قفل بالبصمة</b><span>يطلب بصمتك أو رمز الجوال عند فتح Aurivex</span></span>
          <button type="button" role="switch" class="sw ${P.lockOn() ? "on" : ""}" id="phLock"><i></i></button></label>
        ${P.update().newer ? `<p><b class="up">يوجد إصدار أحدث (${P.update().latest}).</b> ${P.update().url ? `<a class="btn sm primary" href="${P.update().url}">تنزيل التحديث</a>` : "افتح Aurivex على الكمبيوتر ليظهر رابط التحديث."}</p>` : `<p class="small muted">الإصدار ${P.update().version} (الأحدث).</p>`}
        ${P.code && P.code() ? `<div class="pair"><span class="muted">رمز الجوال لصديقك</span><b class="num" style="font-size:15px;letter-spacing:0">${esc(P.code())}</b><button class="btn sm" id="phCode">نسخ</button></div>` : ""}
        ${P.people().length > 1 ? `<div class="row"><span>هذا الجوال لـ: <b>${esc(P.person().display || P.person().username || "")}</b> ${P.isOwner() ? "(صاحب التطبيق)" : ""}</span><button class="btn sm" id="phWho">تغيير</button></div>` : ""}
        <p class="small muted">كل الشاشات والأزرار هنا نفسها التي على الكمبيوتر. ويدجت Aurivex: اضغط مطولاً على الشاشة الرئيسية للجوال ← الأدوات ← Aurivex.</p>`;
      v.querySelector(".control").prepend(box);
      $("#phTest").onclick = () => P.testNotification();
      box.querySelectorAll("[data-phg]").forEach((c) => c.onchange = () => { P.setGroups([...box.querySelectorAll("[data-phg]:checked")].map((x) => x.value)); toast("حُفظت أسواق إشعارات هذا الجوال"); });
      $("#phLock").onclick = async (e) => { const b = e.currentTarget, on = !b.classList.contains("on"); try { await P.setLock(on); b.classList.toggle("on", on); toast(on ? "فُعّل القفل بالبصمة" : "أُلغي القفل"); } catch (err) { toast(err.message || "لم يُفعَّل", 5000); } };
      $("#phRefresh").onclick = async () => { await P.refresh(); toast("تم التحديث"); route(); };
      $("#phUnpair").onclick = () => { if (confirm("فك ربط هذا الجوال؟")) P.unpair(); };
      if ($("#phWho")) $("#phWho").onclick = () => P.choosePerson();
      if ($("#phCode")) $("#phCode").onclick = async () => { try { await navigator.clipboard.writeText(P.code()); toast("نُسخ الرمز: أرسله لصديقك فقط"); } catch (_) { toast(P.code(), 8000); } };
      v.querySelectorAll("#appPanel, #renderForm").forEach((x) => x.closest("section") && x.closest("section").classList.add("hidden"));
    }
    const apBox = P ? null : $("#appPanel");
    if (apBox) api("/api/phoneapp").then((a) => {
      apBox.innerHTML = `<h2>${ic("phone")} تطبيق Aurivex للجوال (أندرويد)</h2>
        <div class="grid g2">
          <div><span class="muted small">رمز الجوال: يُكتب مرة واحدة في التطبيق (لك ولصديقك)</span>
            <div class="code-big num" dir="ltr">${esc(a.code)}</div>
            <button class="btn sm" id="copyCode">${ic("check", 14)} نسخ الرمز</button></div>
          <div>${a.apk ? `<p>ملف التطبيق جاهز: <b class="num">Aurivex-Android.apk</b> <span class="muted">(${a.apk_mb} م.ب · ${ago(a.apk_built)})</span></p>` : '<p class="muted">ملف التطبيق غير موجود بعد.</p>'}
            <div class="row"><button class="btn primary" id="sendApk" ${a.apk && a.tg_phones ? "" : "disabled"}>${ic("phone", 16)} أرسل التطبيق إلى تيليجرام${a.tg_phones ? ` (${a.tg_phones} جوال)` : ""}</button>
              <button class="btn" id="pubFeed">${ic("radar", 16)} حدّث الجوال الآن</button></div>
            <p class="small muted">${a.last_publish ? "آخر تحديث وصل للجوال: " + ago(a.last_publish) : "يتحدث الجوال تلقائياً كل دقيقة عند وجود جديد."}${a.error ? ` · <span class="down">${esc(a.error)}</span>` : ""}</p>
            <div id="apkQr" class="qr-wrap hidden"></div></div>
        </div>
        <ol class="steps-mini"><li>اضغط «أرسل التطبيق إلى تيليجرام»، أو انسخ الملف من مجلد Aurivex على سطح المكتب إلى الجوال.</li>
          <li>على الجوال افتح الملف ثم «تثبيت». إذا طلب إذناً فاسمح بالتثبيت من هذا المصدر.</li>
          <li>افتح Aurivex واكتب رمز الجوال أعلاه، ثم اسمح بالإشعارات.</li>
          <li>من «الإعدادات» في التطبيق اضغط «جرّب» لتسمع صوت Aurivex. صديقك يفعل الشيء نفسه بالرمز نفسه.</li></ol>
        <p class="small muted">يعمل والكمبيوتر مطفأ: الماسح السحابي يمسح وينشر للجوال كل 5 دقائق، والجوال يفحص في الخلفية كل 15 دقيقة تقريباً ويرن بصوت Aurivex.</p>`;
      const cc = $("#copyCode"); if (cc) cc.onclick = () => navigator.clipboard.writeText(a.code).then(() => toast("نُسخ الرمز"));
      const link = (a.dl || [])[0];
      if (a.apk && link) {
        const drawQr = () => {
          const q = window.qrcode(0, "M"); q.addData(link.url); q.make();
          const box = $("#apkQr"); if (!box) return;
          box.innerHTML = `<div class="qr-box">${q.createSvgTag(4, 2)}</div><p class="small"><b>أسرع طريقة:</b> صوّر هذا الرمز بكاميرا الجوال، فينزل ملف التطبيق مباشرة${link.kind === "lan" ? " (الجوال على نفس الواي فاي)" : ""}. ثم اضغط الملف ← «تثبيت».</p>`;
          box.classList.remove("hidden");
        };
        if (window.qrcode) drawQr(); else { const sc = document.createElement("script"); sc.src = "/static/vendor/qrcode.js"; sc.onload = drawQr; document.head.appendChild(sc); }
      }
      const sa = $("#sendApk"); if (sa) sa.onclick = async () => { sa.disabled = true; sa.textContent = "يرسل…"; try { const r = await api("/api/phoneapp/send", { method: "POST" }); toast(`أُرسل التطبيق إلى ${r.sent} جوال عبر تيليجرام`, 5000); } catch (err) { toast(err.message, 6000); } route(); };
      const pf = $("#pubFeed"); if (pf) pf.onclick = async () => { pf.disabled = true; try { const r = await api("/api/phoneapp/publish", { method: "POST" }); toast(r.ok ? "وصل التحديث إلى الجوال" : "تعذّر التحديث الآن", 4000); } catch (err) { toast(err.message, 5000); } route(); };
    }).catch(() => {});
    const waBox = $("#waPanel");
    if (waBox) api("/api/whatsapp").then((w) => {
      waBox.innerHTML = `<h2>${ic("phone")} واتساب (اختياري)</h2>
        ${w.phones.length ? `<p>مرتبط: ${w.phones.map((p) => `<b class="num">${esc(p.phone)}</b>`).join("، ")} <button class="btn sm" id="waClear">إلغاء الربط</button></p>` : ""}
        <ol class="steps-mini"><li>افتح موقع <b class="num">callmebot.com</b> ← قسم WhatsApp، وخذ رقم البوت الحالي من هناك واحفظه في جهات اتصالك.</li>
          <li>أرسل له من واتساب: <b class="num">I allow callmebot to send me messages</b></li><li>سيرد عليك بمفتاح (APIKEY). اكتب رقمك والمفتاح هنا:</li></ol>
        <form id="waForm" class="row"><input name="phone" dir="ltr" placeholder="+9665xxxxxxx" style="max-width:200px"><input name="apikey" dir="ltr" placeholder="APIKEY" style="max-width:160px"><button class="btn primary">${ic("check", 16)} اربط واتساب</button></form>
        <p class="small muted">خدمة مجانية للاستخدام الشخصي من طرف ثالث، ترسل نصاً فقط. تيليجرام وإشعارات التطبيق تبقى الأساس.</p>`;
      const f = $("#waForm"); if (f) f.onsubmit = async (e) => { e.preventDefault(); const fd = new FormData(f); try { const r = await api("/api/whatsapp", { method: "POST", body: { phone: fd.get("phone"), apikey: fd.get("apikey") } }); toast(r.sent ? "رُبط واتساب ووصلتك رسالة تجربة" : "حُفظ، لكن رسالة التجربة لم تصل. تأكد من المفتاح", 5000); route(); } catch (err) { toast(err.message, 5000); } };
      const c = $("#waClear"); if (c) c.onclick = async () => { await api("/api/whatsapp", { method: "DELETE" }); route(); };
    }).catch(() => {});
    $("#tAlert").onclick = () => api("/api/alerts/test", { method: "POST" }).then(pollAlerts);
    $("#nPerm").onclick = async () => { if ("Notification" in window) { await Notification.requestPermission(); route(); } };
    const f = $("#tgForm");
    if (f) f.onsubmit = async (e) => { e.preventDefault(); try { const r = await api("/api/telegram/token", { method: "POST", body: { token: new FormData(f).get("token") } }); toast("تم ربط البوت @" + r.bot); route(); } catch (err) { toast(err.message, 5000); } };
    const nc = $("#newCode"); if (nc) nc.onclick = async () => { await api("/api/telegram/code", { method: "POST" }); route(); };
    const tt = $("#tgTest"); if (tt) tt.onclick = async () => { try { const r = await api("/api/telegram/test", { method: "POST" }); toast(`أُرسل إلى ${r.sent} جوال`); } catch (err) { toast(err.message, 5000); } };
    v.querySelectorAll("[data-rm]").forEach((b) => b.onclick = async () => { if (confirm("إزالة هذا الجوال من التنبيهات؟")) { await api("/api/telegram/chat/" + encodeURIComponent(b.dataset.rm), { method: "DELETE" }); route(); } });
    $("#pwLocal").onsubmit = async (e) => { e.preventDefault(); try { await api("/api/password/local", { method: "POST", body: { new: new FormData(e.target).get("new") } }); toast("حُفظت كلمة مرور الجوال"); e.target.reset(); } catch (err) { toast(err.message, 5000); } };
    if (location.hash.includes("tg")) $("#tgPanel").scrollIntoView();
    const rf = $("#renderForm");
    if (rf) rf.onsubmit = async (e) => { e.preventDefault(); const b = rf.querySelector("button"); b.disabled = true; b.textContent = "يجهّز السيرفر… (دقيقة)";
      try { const r = await api("/api/cloudhost/setup", { method: "POST", body: { key: new FormData(rf).get("key") } }); toast("تم إنشاء السيرفر: " + r.url, 6000); route(); }
      catch (err) { toast(err.message, 8000); b.disabled = false; b.textContent = "شغّل السيرفر"; } };
    const cu = $("#cloudUpd"); if (cu) cu.onclick = async () => { cu.disabled = true; try { await api("/api/cloudhost/setup", { method: "POST", body: {} }); toast("يُحدَّث السيرفر الآن"); } catch (err) { toast(err.message, 6000); } cu.disabled = false; };
    const cc = $("#cpCloud"); if (cc) cc.onclick = () => navigator.clipboard.writeText(ch.url).then(() => toast("نُسخ الرابط"));
    const cp = $("#cpUrl"); if (cp) cp.onclick = () => { navigator.clipboard.writeText(ph.tunnel.url).then(() => toast("نُسخ الرابط")); };
  };

  // ------------------------------------------------------------ live alerts (toast + chime + system notification)
  let alertLast = Number(localStorage.getItem("aurivex-alert-last") || 0);
  let alertsSeeded = false;
  function chime(kind) {
    if (state.settings && state.settings.sound === false) return;
    try {
      const ctx = chime.ctx || (chime.ctx = new (window.AudioContext || window.webkitAudioContext)());
      const notes = kind === "in_zone" ? [784, 988, 1175] : kind === "approach" ? [660, 784] : [880, 1109];
      notes.forEach((f, i) => {
        const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * 0.16;
        o.type = "sine"; o.frequency.value = f;
        g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.25, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.5);
        o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 0.55);
      });
    } catch (_) {}
  }
  function showAlert(a) {
    const box = $("#alerts");
    const el = document.createElement("div");
    el.className = "alert-card k-" + a.kind;
    el.innerHTML = a.kind === "new_signal" ? `<div class="ac-ic">${hallmark({ id: a.signal_id, grade: "", status: "ACTIVE" }, 40, true)}</div>
      <div class="ac-body"><b>${esc(a.title)}</b><p>${esc(a.body).replace(/\n/g, "<br>")}</p></div><button class="icon-btn ac-x" aria-label="إغلاق">${ic("x", 14)}</button>` : `<div class="ac-ic">${ic(a.kind === "health" ? "alert" : a.kind === "cancel" ? "x" : a.kind === "in_zone" ? "check" : a.kind === "approach" ? "clock" : a.kind === "outcome" ? "target" : a.kind === "news" ? "alert" : "bolt", 20)}</div>
      <div class="ac-body"><b>${esc(a.title)}</b><p>${esc(a.body).replace(/\n/g, "<br>")}</p></div><button class="icon-btn ac-x" aria-label="إغلاق">${ic("x", 14)}</button>`;
    el.querySelector(".ac-x").onclick = (e) => { e.stopPropagation(); el.remove(); };
    if (a.signal_id) el.onclick = () => { openSignal(a.signal_id); el.remove(); };
    box.prepend(el);
    [...box.children].slice(2).forEach((x) => x.remove());
    setTimeout(() => el.remove(), a.kind === "in_zone" || a.kind === "new_signal" ? 60000 : 20000);
    chime(a.kind);
    if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
      try { new Notification(a.title, { body: a.body, icon: "/static/icons/icon.svg", tag: "aurivex-" + a.id }); } catch (_) {}
    }
  }
  async function pollAlerts() {
    try {
      const r = await api("/api/alerts?since=" + (alertsSeeded ? alertLast : Math.max(0, alertLast)));
      if (!alertsSeeded && !localStorage.getItem("aurivex-alert-last")) { alertLast = r.last; alertsSeeded = true; localStorage.setItem("aurivex-alert-last", alertLast); return; }
      alertsSeeded = true;
      r.items.filter((a) => a.id > alertLast && a.title).slice(-4).forEach(showAlert);
      if (r.last > alertLast) { alertLast = r.last; localStorage.setItem("aurivex-alert-last", alertLast); }
    } catch (_) {}
  }
  function scannerPill() {
    const el = $("#scanPill"); if (!el || !state.settings) return;
    const on = state.settings.scanner_on;
    el.className = "scan-pill " + (on ? "on" : "off");
    el.innerHTML = `<i></i>${on ? "الماسح يعمل" : "الماسح متوقف"}`;
  }

  VIEWS.signals = async (v) => {
    let tab = "active";
    const draw = async () => {
      const rows = await api("/api/signals?status=" + tab);
      v.innerHTML = `<div class="tabs"><button data-t="active" class="${tab === "active" ? "on" : ""}">النشطة</button><button data-t="closed" class="${tab === "closed" ? "on" : ""}">المغلقة</button><button data-t="all" class="${tab === "all" ? "on" : ""}">الكل</button></div>
        <section class="panel pad0"><header class="tbl-head"><h2>${ic("bolt")} ${tab === "active" ? "الإشارات النشطة" : tab === "closed" ? "الإشارات المغلقة" : "كل الإشارات"} <span class="muted small num">${rows.length}</span></h2>
          <span class="muted small">اضغط أي صف لفتح بطاقة الصفقة</span></header>${signalsTable(rows, tab !== "active")}</section>`;
      v.querySelectorAll("[data-t]").forEach((b) => b.onclick = () => { tab = b.dataset.t; draw(); });
      bindSignalClicks(v);
    };
    await draw();
  };

  VIEWS.scanner = async (v) => {
    const rows = await api("/api/scanner");
    if (!rows.length) { v.innerHTML = '<div class="card empty"><b>المحرك يجهّز بيانات الأسواق</b>أول مسح يستغرق دقيقتين تقريباً.</div>'; return; }
    const cls = { forex: "فوركس", metal: "معادن", commodity: "سلع", crypto: "كريبتو", meme: "ميم", index: "مؤشرات", stock: "أسهم", etf: "صناديق" };
    let filter = "all";
    const draw = () => {
      const list = rows.filter((r) => filter === "all" || r.asset_class === filter);
      v.innerHTML = `<div class="tabs"><button data-f="all" class="${filter === "all" ? "on" : ""}">الكل</button>${Object.entries(cls).map(([k, t]) => `<button data-f="${k}" class="${filter === k ? "on" : ""}">${t}</button>`).join("")}</div>
      <div class="card pad0 table-wrap"><table><thead><tr><th>الأداة</th><th>السعر</th><th>التغير</th><th>الحالة</th><th>الاتجاه / الأعلى</th><th>RSI</th><th>ADX</th><th>الطقس</th><th>استراتيجيات مُثبتة</th><th>الفرصة</th></tr></thead><tbody>
      ${list.map((r) => `<tr class="click" data-chart="${esc(r.symbol)}"><td><b>${esc(r.name_ar)}</b><div class="faint small num">${esc(r.symbol)}</div></td>
        <td class="num">${r.price != null ? px(r.symbol, r.price) : "—"}</td><td class="num ${r.change_pct >= 0 ? "up" : "down"}">${r.change_pct != null ? sgn(r.change_pct) + "%" : "—"}</td>
        <td>${esc(r.regime_ar || "—")}</td><td>${r.trend === 1 ? '<span class="up">▲</span>' : r.trend === -1 ? '<span class="down">▼</span>' : "•"} / ${r.htf_trend === 1 ? '<span class="up">▲</span>' : r.htf_trend === -1 ? '<span class="down">▼</span>' : "•"}</td>
        <td class="num">${r.rsi != null ? fx(r.rsi, 0) : "—"}</td><td class="num">${r.adx != null ? fx(r.adx, 0) : "—"}</td>
        <td><span class="status-dot s-${esc(r.status)}"></span> ${esc(r.label)}</td>
        <td>${(r.validated || []).map((x) => `<span class="tag">${esc(x.tf)} ${esc(x.grade)}</span>`).join(" ") || '<span class="faint">—</span>'}</td>
        <td><div class="bar" style="width:80px"><i style="width:${Math.min(100, (r.opportunity / 8) * 100)}%"></i></div></td></tr>`).join("")}
      </tbody></table></div><p class="small muted mt">الترتيب حسب درجة الفرصة: الطقس + عدد الاستراتيجيات المُثبتة + الإشارات النشطة. اضغط على أي أداة لفتح الرسم.</p>`;
      v.querySelectorAll("[data-f]").forEach((b) => b.onclick = () => { filter = b.dataset.f; draw(); });
      bindChartLinks(v);
    };
    draw();
  };

  // ------------------------------------------------------------ analysis platform (pro chart)
  const CLASS_AR = { metal: "المعادن", forex: "الفوركس", crypto: "الكريبتو", meme: "الميم", index: "المؤشرات", stock: "الأسهم", etf: "الصناديق", commodity: "السلع" };
  let chartInst = null;
  VIEWS.chart = async (v, arg) => {
    let [sym = localStorage.getItem("aurivex-chart-sym") || "XAUUSD", tf0] = (arg || "").split(":");
    if (!state.instruments[sym]) sym = "XAUUSD";
    localStorage.setItem("aurivex-chart-sym", sym);
    const ins = Object.values(state.instruments);
    const groups = {};
    ins.forEach((i) => (groups[i.asset_class] = groups[i.asset_class] || []).push(i));
    v.innerHTML = `<div class="ap">
      <aside class="ap-list panel pad0"><div class="ap-search"><input id="apq" placeholder="ابحث: ذهب، BTC، يورو…" autocomplete="off"></div>
        <div id="apl">${Object.entries(groups).map(([k, arr]) => `<div class="ap-g">${CLASS_AR[k] || k}</div>${arr.map((i) => `<button class="ap-row ${i.symbol === sym ? "on" : ""}" data-s="${esc(i.symbol)}" data-n="${esc((i.name_ar + " " + i.name_en + " " + i.symbol).toLowerCase())}">${badge(i.symbol)}<span class="ap-n">${esc(i.name_ar)}</span><span class="ap-p num" data-qp="${esc(i.symbol)}">—</span><span class="ap-c num" data-qc="${esc(i.symbol)}"></span></button>`).join("")}`).join("")}</div></aside>
      <section class="ap-main panel"><header class="ap-title"><div class="row">${badge(sym)}<h2>${esc(state.instruments[sym].name_ar)}</h2><span class="muted num small">${esc(sym)}</span></div><div id="apv" class="row"></div></header>
        <div id="cp" class="cp-host"></div></section></div>`;
    const quotes = { data: {} };
    const pullQuotes = async () => {
      try { quotes.data = await api("/api/quotes"); } catch (_) { return; }
      Object.entries(quotes.data).forEach(([k, q]) => {
        const pe = v.querySelector(`[data-qp="${k}"]`), ce = v.querySelector(`[data-qc="${k}"]`);
        if (pe) { const old = pe.textContent; pe.textContent = px(k, q.price); if (old !== "—" && old !== pe.textContent) { pe.classList.remove("flash-up", "flash-dn"); void pe.offsetWidth; pe.classList.add(q.price >= parseFloat(old.replace(/,/g, "")) ? "flash-up" : "flash-dn"); } }
        if (ce) { ce.textContent = (q.chg >= 0 ? "+" : "") + q.chg.toFixed(2) + "%"; ce.className = "ap-c num " + (q.chg >= 0 ? "up" : "down"); }
      });
    };
    pullQuotes();
    const qt = setInterval(() => { if (!location.hash.startsWith("#/chart")) return clearInterval(qt); pullQuotes(); }, 10000);
    if (chartInst) chartInst.destroy();
    const instMap = Object.fromEntries(ins.map((i) => [i.symbol, i]));
    chartInst = ChartPro.mount($("#cp"), {
      symbol: sym, tf: tf0, instruments: instMap,
      load: (s2, t) => api(`/api/candles/${s2}/${t}?n=900`),
      quote: async (s2) => { const q = quotes.data[s2]; return q ? q.price : null; },
      onAlert: async (s2, price) => {
        const p2 = +Number(price).toPrecision(6);
        if (!confirm(`تنبيه عندما يصل ${instMap[s2] ? instMap[s2].name_ar : s2} إلى ${p2}؟`)) return;
        try { await api("/api/pricealerts", { method: "POST", body: { symbol: s2, price: p2 } }); toast("سيصلك تنبيه بصوت عند وصول السعر"); } catch (e) { toast(e.message, 5000); }
      },
    });
    $("#apq").oninput = (e) => { const q = e.target.value.trim().toLowerCase(); v.querySelectorAll(".ap-row").forEach((r) => { r.style.display = !q || r.dataset.n.includes(q) ? "" : "none"; }); };
    v.querySelectorAll(".ap-row").forEach((r) => r.onclick = () => (location.hash = "#/chart/" + r.dataset.s));
    try {
      const w = await api("/api/watch?group=all");
      const x = w.items.find((i) => i.symbol === sym);
      if (x && $("#apv")) $("#apv").innerHTML = `<span class="tag"><span class="status-dot s-${esc(x.status)}"></span> ${esc(x.label || "")}</span><span class="tag">الجاهزية <b class="num">${fx(x.readiness, 1)}</b>/10</span>${x.bias ? `<span class="tag ${x.bias === 1 ? "up" : "down"}">${x.bias === 1 ? "ميل للشراء" : "ميل للبيع"}</span>` : ""}`;
    } catch (_) {}
  };

  // ------------------------------------------------------------ live markets
  VIEWS.markets = async (v) => {
    const ins = Object.values(state.instruments);
    const groups = {};
    ins.forEach((i) => (groups[i.asset_class] = groups[i.asset_class] || []).push(i));
    v.innerHTML = `<p class="muted mb">أسعار مباشرة لكل الأسواق، تتحدث كل 10 ثوانٍ. اضغط أي سوق لفتح منصة التحليل.</p>
      ${Object.entries(groups).map(([k, arr]) => `<section class="mk-sec"><h2>${CLASS_AR[k] || k}</h2><div class="mk-grid">${arr.map((i) => `<a class="mk-card" href="#/chart/${esc(i.symbol)}">
        <div class="row">${badge(i.symbol)}<div><b>${esc(i.name_ar)}</b><div class="faint small num">${esc(i.symbol)}</div></div></div>
        <div class="mk-px num" data-qp="${esc(i.symbol)}">—</div><div class="mk-row"><span class="num" data-qc="${esc(i.symbol)}"></span><span class="faint small num" data-qr="${esc(i.symbol)}"></span></div></a>`).join("")}</div></section>`).join("")}`;
    const pull = async () => {
      let q; try { q = await api("/api/quotes"); } catch (_) { return; }
      Object.entries(q).forEach(([k, x]) => {
        const pe = v.querySelector(`[data-qp="${k}"]`), ce = v.querySelector(`[data-qc="${k}"]`), re = v.querySelector(`[data-qr="${k}"]`);
        if (pe) { const old = pe.textContent; pe.textContent = px(k, x.price); if (old !== "—" && old !== pe.textContent) { pe.classList.remove("flash-up", "flash-dn"); void pe.offsetWidth; pe.classList.add(x.price >= parseFloat(old.replace(/,/g, "")) ? "flash-up" : "flash-dn"); } }
        if (ce) { ce.textContent = (x.chg >= 0 ? "▲ " : "▼ ") + Math.abs(x.chg).toFixed(2) + "%"; ce.className = "num " + (x.chg >= 0 ? "up" : "down"); }
        if (re && x.high != null) re.textContent = `${px(k, x.low)} – ${px(k, x.high)}`;
      });
    };
    await pull();
    const t = setInterval(() => { if (!location.hash.startsWith("#/markets")) return clearInterval(t); pull(); }, 10000);
  };

  // ------------------------------------------------------------ chat
  function chatBubble(m) {
    const cards = (m.cards || []).map((c) => {
      if (c.type === "signal") return `<button class="chat-card" data-sig="${esc(c.id)}">${ic("bolt", 16)} افتح بطاقة الصفقة</button>`;
      if (c.type === "market") return `<a class="chat-mk" href="#/chart/${esc(c.symbol)}">${badge(c.symbol)}<div><b>${esc(c.name_ar)}</b><div class="small muted">${esc((c.why || [])[0] || "")}</div></div>
        <div class="chat-mk-r"><b class="num">${c.price != null ? px(c.symbol, c.price) : "—"}</b><span class="small">الجاهزية <b class="num">${fx(c.ready, 1)}</b></span>${c.bias ? `<span class="tag ${c.bias === 1 ? "up" : "down"}">${c.bias === 1 ? "ميل للشراء" : "ميل للبيع"}</span>` : ""}</div></a>`;
      return "";
    }).join("");
    return `<div class="msg ${m.role === "me" ? "me" : "bot"}"><div class="bub"><p>${esc(m.text).replace(/\n/g, "<br>")}</p>${cards}<time>${new Date(m.ts * 1000).toLocaleTimeString("ar-EG-u-nu-latn", { hour: "2-digit", minute: "2-digit" })}</time></div></div>`;
  }
  function alertBubble(a) {
    const k = { new_signal: "bolt", in_zone: "check", approach: "clock", manage: "target", outcome: "chain", news: "alert", health: "alert", cancel: "x" }[a.kind] || "bell";
    return `<div class="msg bot alert-msg k-${esc(a.kind)}"><div class="bub">${ic(k, 16)}<b>${esc(a.title)}</b><p>${esc(a.body).replace(/\n/g, "<br>")}</p>
      ${a.signal_id ? `<button class="chat-card" data-sig="${esc(a.signal_id)}">${ic("bolt", 14)} بطاقة الصفقة</button>` : ""}<time>${new Date(a.ts * 1000).toLocaleString("ar-EG-u-nu-latn", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</time></div></div>`;
  }
  VIEWS.reports = async (v) => {
    const r = await api("/api/reports");
    const rep = (x, title) => `<section class="panel"><h2>${title} <span class="muted small num">${x.n} صفقة · ${sgn(x.total_r)}R</span></h2>
      ${x.strategies.length ? `<table class="sig-table"><thead><tr><th>الاستراتيجية</th><th>صفقات</th><th>فوز</th><th>الصافي</th><th>الملاحظة</th></tr></thead><tbody>
        ${x.strategies.map((b) => `<tr><td><b>${esc(b.name_ar)}</b></td><td class="num">${b.n}</td><td class="num">${pct(b.win_rate)}</td><td class="num ${b.r >= 0 ? "up" : "down"}">${sgn(b.r)}R</td><td class="small">${esc(b.tips.join(" "))}</td></tr>`).join("")}</tbody></table>`
        : '<p class="muted">لم تُغلق توصيات في هذه الفترة بعد.</p>'}</section>`;
    const c = r.corr || { symbols: [] };
    const cell = (x) => x == null ? "<td>—</td>" : `<td class="num" style="background:${x >= 0 ? `rgba(34,197,94,${Math.abs(x) * 0.45})` : `rgba(239,68,68,${Math.abs(x) * 0.45})`}">${x.toFixed(2)}</td>`;
    const cot = r.cot || {};
    v.innerHTML = `<div class="page-head"><h1>التقارير</h1><p class="muted">أخطاء الاستراتيجيات وما يُصلح، ومقارنة الشهر، وارتباط الأسواق، ومراكز الكبار في الذهب. يصلك تقرير الأسبوع كل أحد صباحاً.</p></div>
      <div class="grid g2">${rep(r.week, "تقرير الأسبوع: الأخطاء وما يُصلح")}${rep(r.month, "مقارنة الشهر: الأقوى والأضعف")}</div>
      <section class="panel mt"><h2>${ic("radar")} ارتباط الأسواق (${c.days || 60} يوماً)</h2><p class="muted small">قريب من +1: يتحركان معاً، فصفقتان فيهما بالاتجاه نفسه رهان واحد. قريب من −1: عكس بعضهما.</p>
        <div class="table-wrap"><table class="corr"><thead><tr><th></th>${(c.names || []).map((n) => `<th>${esc(n)}</th>`).join("")}</tr></thead><tbody>
        ${(c.names || []).map((n, i) => `<tr><th>${esc(n)}</th>${c.matrix[i].map(cell).join("")}</tr>`).join("")}</tbody></table></div></section>
      <section class="panel mt"><h2>${ic("chart")} الذهب: مراكز كبار المضاربين (COT)</h2>
        ${cot.error ? `<p class="muted">تعذّر جلب بيانات CFTC الآن.</p>` : `<p>آخر تقرير <b class="num">${esc(cot.date || "")}</b>: صافي مراكز الكبار <b class="num">${(cot.net || 0).toLocaleString("en-US")}</b> عقداً (${(cot.change || 0) >= 0 ? "+" : ""}${(cot.change || 0).toLocaleString("en-US")} عن الأسبوع السابق).</p>
          <p>مؤشر الازدحام: <b class="num">${cot.index}/100</b> — ${esc(cot.verdict || "")}</p><p class="small muted">المصدر: هيئة تداول السلع الأمريكية (CFTC)، يصدر كل جمعة. قراءة مساعدة فقط، وليست إشارة دخول.</p>`}</section>`;
  };

  VIEWS.roadmap = async (v) => {
    const r = await fetch("/static/roadmap.json?v=" + (Date.now() + clockSkew * 1000)).then((x) => x.json());
    const all = r.groups.flatMap((g) => g.items);
    const n = (k) => all.filter((i) => i[0] === k).length;
    const tab = state.rmTab || "all";
    v.innerHTML = `<div class="page-head"><h1>خارطة التطوير</h1>
        <p class="muted">${all.length} اقتراحاً مرتبة في ${r.groups.length} أقسام. <b class="up">${n("done")} تعمل الآن</b>، و${n("next")} في الدفعة التالية، و${n("later")} لاحقاً، و${n("ok")} لا تُفعَّل إلا بموافقتك (تكلفة أو تداول حقيقي).</p></div>
      <div class="seg-tabs">${[["all", "الكل"], ["done", "يعمل الآن"], ["next", "التالي"], ["later", "لاحقاً"], ["ok", "يحتاج موافقتك"]].map(([k, t]) => `<button data-rt="${k}" class="${k === tab ? "on" : ""}">${t}</button>`).join("")}</div>
      <div class="rm-grid">${r.groups.map((g) => { const items = g.items.filter((i) => tab === "all" || i[0] === tab); if (!items.length) return "";
        const d = g.items.filter((i) => i[0] === "done").length;
        return `<section class="panel rm-card"><div class="row spread"><h2>${esc(g.title)}</h2><span class="muted small num">${d}/${g.items.length}</span></div>
          <div class="rm-bar"><i style="width:${Math.round(d / g.items.length * 100)}%"></i></div>
          <ul class="rm-list">${items.map(([k, t, h]) => `<li class="rm-${k}"><span class="rm-chip">${esc(r.legend[k])}</span><div><b>${esc(t)}</b><span>${esc(h)}</span></div></li>`).join("")}</ul></section>`; }).join("")}</div>`;
    v.querySelectorAll("[data-rt]").forEach((b) => b.onclick = () => { state.rmTab = b.dataset.rt; VIEWS.roadmap(v); });
  };

  VIEWS.chat = async (v) => {
    const d = await api("/api/chat");
    const items = [...d.messages.map((m) => ({ ts: m.ts, html: chatBubble(m) })), ...d.alerts.filter((a) => a.title).map((a) => ({ ts: a.ts, html: alertBubble(a) }))].sort((x, y) => x.ts - y.ts);
    v.innerHTML = `<div class="chat">
      <div class="chat-log" id="clog">${items.map((x) => x.html).join("") || '<div class="empty-row">هنا تصلك التوصيات والتنبيهات كرسائل. اكتب سؤالك بالأسفل، مثلاً «الذهب».</div>'}</div>
      <div class="chat-quick">${["الذهب", "الميم", "الكريبتو", "الفوركس", "إشارات", "تقرير", "مخاطري", "عملات جديدة"].map((q) => `<button data-q="${q}">${q}</button>`).join("")}</div>
      <form class="chat-in" id="cform"><input id="cin" placeholder="اكتب: الذهب، بيتكوين، إشارات، تقرير…" autocomplete="off" maxlength="300"><button class="btn primary">${ic("send", 16)} إرسال</button></form></div>`;
    const log = $("#clog"); log.scrollTop = log.scrollHeight;
    bindSignalClicks(log);
    const send = async (text) => {
      if (!text.trim()) return;
      log.insertAdjacentHTML("beforeend", chatBubble({ role: "me", text, ts: (Date.now() + clockSkew * 1000) / 1000 }));
      log.insertAdjacentHTML("beforeend", '<div class="msg bot typing"><div class="bub"><i></i><i></i><i></i></div></div>'); log.scrollTop = log.scrollHeight;
      try { const r = await api("/api/chat", { method: "POST", body: { text } }); log.querySelector(".typing")?.remove();
        r.messages.filter((m) => m.role === "bot").forEach((m) => log.insertAdjacentHTML("beforeend", chatBubble(m))); bindSignalClicks(log); log.scrollTop = log.scrollHeight; }
      catch (e) { log.querySelector(".typing")?.remove(); toast(e.message); }
    };
    $("#cform").onsubmit = (e) => { e.preventDefault(); const t = $("#cin").value; $("#cin").value = ""; send(t); };
    v.querySelectorAll("[data-q]").forEach((b) => b.onclick = () => send(b.dataset.q));
  };

  // ------------------------------------------------------------ new coin monitor
  VIEWS.coins = async (v) => {
    const draw = async () => {
      const d = await api("/api/newcoins");
      const rows = d.rows || [];
      v.innerHTML = `<section class="panel"><div class="row spread"><div><h2>${ic("radar")} مراقب العملات الجديدة والميم</h2>
          <p class="muted small" style="margin:4px 0 0">يفحص كل 6 ساعات أنشط العملات على Binance التي لا نتابعها بعد. الموثوقة تدخل النظام تلقائياً (حد أقصى ${d.max})، ويختبرها المختبر قبل أي إشارة.</p></div>
          <button class="btn primary" id="cscan">${ic("scan", 16)} افحص الآن</button></div>
        ${d.ts ? `<p class="small faint">آخر فحص ${ago(d.ts)}</p>` : '<p class="small muted">لم يكتمل أول فحص بعد. اضغط «افحص الآن» (يأخذ دقيقة تقريباً).</p>'}</section>
        <div class="coin-grid mt">${rows.map((r) => `<article class="coin-card v-${esc(r.verdict)}">
          <header><div class="row"><span class="sym-badge c-${esc(r.cls)}">${esc(r.base.slice(0, 5))}</span><div><b>${esc(r.base)}</b><div class="small faint">${r.cls === "meme" ? "عملة ميم" : "عملة مشفرة"}${r.trending ? " · رائجة الآن" : ""}</div></div></div>
            <div class="coin-score"><b class="num">${r.score}</b><small>/100</small></div></header>
          <div class="coin-verdict">${esc(r.verdict_ar)}</div>
          <div class="coin-px"><b class="num">${Number(r.price).toPrecision(5)}</b><span class="num ${r.chg24 >= 0 ? "up" : "down"}">${r.chg24 >= 0 ? "+" : ""}${Number(r.chg24).toFixed(1)}%</span></div>
          <ul>${r.good.slice(0, 3).map((g) => `<li class="ok">${ic("check", 13)} ${esc(g)}</li>`).join("")}${r.bad.slice(0, 3).map((g) => `<li class="no">${ic("x", 13)} ${esc(g)}</li>`).join("")}</ul>
          <footer>${r.added ? `<span class="tag up">داخل النظام</span><button class="btn sm" data-rm="${esc(r.symbol)}">إخراج</button>` : r.verdict === "risky" ? '<span class="tag down">لن تُضاف لحمايتك</span>' : `<button class="btn sm" data-add="${esc(r.symbol)}">${ic("check", 14)} أدخلها النظام</button>`}</footer>
        </article>`).join("")}</div>
        ${(d.dynamic || []).length ? `<p class="small muted mt">داخل النظام الآن: ${d.dynamic.map((x) => esc(x.name_en)).join("، ")}</p>` : ""}`;
      $("#cscan").onclick = async (e) => { e.target.disabled = true; e.target.textContent = "يفحص… (دقيقة)"; try { await api("/api/newcoins/scan", { method: "POST" }); toast("اكتمل الفحص"); } catch (err) { toast(err.message, 5000); } draw(); };
      v.querySelectorAll("[data-add]").forEach((b) => b.onclick = async () => { try { await api("/api/newcoins/add", { method: "POST", body: { symbol: b.dataset.add } }); toast("أُضيفت، وسيختبرها المختبر"); state.instruments = Object.fromEntries((await api("/api/instruments")).map((i) => [i.symbol, i])); draw(); } catch (err) { toast(err.message, 5000); } });
      v.querySelectorAll("[data-rm]").forEach((b) => b.onclick = async () => { if (!confirm("إخراج هذه العملة من النظام؟")) return; await api("/api/newcoins/remove", { method: "POST", body: { symbol: b.dataset.rm } }); draw(); });
    };
    await draw();
  };

  VIEWS.calendar = async (v) => {
    let level = "Medium";
    const flags = { USD: "🇺🇸", EUR: "🇪🇺", GBP: "🇬🇧", JPY: "🇯🇵", AUD: "🇦🇺", CAD: "🇨🇦", CHF: "🇨🇭", NZD: "🇳🇿", CNY: "🇨🇳", All: "🌐" };
    const draw = async () => {
      const d = await api("/api/calendar?impact=" + level);
      const days = {};
      d.events.forEach((e) => {
        const k = new Date(e.ts * 1000).toLocaleDateString("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long" });
        (days[k] = days[k] || []).push(e);
      });
      const imp = (e) => `<span class="tag ${e.impact === "High" ? "down" : e.impact === "Medium" ? "warn" : ""}">${esc(e.impact_ar)}</span>`;
      v.innerHTML = `<div class="notice mb">🛡️ <b>قاعدة الحماية:</b> عند أي خبر <b>قوي</b> يتوقف نشر الإشارات على الأسواق المتأثرة من <b>${d.rules.high_before} دقيقة قبل</b> الخبر حتى <b>${d.rules.high_after} دقيقة بعده</b>. وإذا كانت عندك إشارة نشطة يصلك تنبيه قبل الخبر.</div>
        <div class="tabs"><button data-l="High" class="${level === "High" ? "on" : ""}">القوية فقط</button><button data-l="Medium" class="${level === "Medium" ? "on" : ""}">القوية والمتوسطة</button><button data-l="Low" class="${level === "Low" ? "on" : ""}">الكل</button></div>
        ${Object.entries(days).map(([day, evs]) => `<h3>${esc(day)}</h3><div class="card pad0 table-wrap mb"><table>
          ${evs.map((e) => `<tr style="${e.minutes < -60 ? "opacity:.55" : ""}"><td class="num" style="width:70px">${new Date(e.ts * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</td>
            <td style="width:120px">${flags[e.currency] || ""} ${esc(e.currency)}</td><td style="width:80px">${imp(e)}</td>
            <td><b>${esc(e.title_ar)}</b>${e.title_ar !== e.title ? `<div class="faint small" dir="ltr" style="text-align:right">${esc(e.title)}</div>` : ""}</td>
            <td class="small muted">${e.forecast ? "المتوقع <b class='num'>" + esc(e.forecast) + "</b>" : ""}${e.previous ? " · السابق <span class='num'>" + esc(e.previous) + "</span>" : ""}</td>
            <td class="small" style="width:120px">${e.minutes > 0 ? "بعد " + fmtMin(e.minutes) : e.minutes > -60 ? '<span class="down">الآن / صدر للتو</span>' : '<span class="faint">صدر</span>'}</td>
            <td class="small faint" style="width:110px">${e.affects.length} سوق متأثر</td></tr>`).join("")}</table></div>`).join("") || '<div class="card empty"><b>لا توجد أحداث</b></div>'}
        <p class="small muted">المصدر: تقويم Fair Economy الأسبوعي (مجاني). الأوقات بتوقيت جهازك.</p>`;
      v.querySelectorAll("[data-l]").forEach((b) => b.onclick = () => { level = b.dataset.l; draw(); });
    };
    await draw();
  };

  // ------------------------------------------------------------ unified accounts: one dashboard, each person his own
  const ST_AR = { linking: ["⏳ قيد الربط", "warn"], pending: ["⏳ قيد الإضافة", "warn"], ready: ["متصل ✅", "up"], new: ["يتحقق…", "warn"], error: ["خطأ ⛔", "down"], planned: ["قريباً", "warn"], unlinked: ["غير مربوط", "warn"] };
  const MODE_AR = { paper: "تجريبي داخلي", testnet: "شبكة اختبار", demo: "ديمو", live: "حقيقي" };
  const LOGK_AR = { account: "إضافة", settings: "إعدادات", verify: "تحقق", order: "أمر", skip: "تخطّي", close: "إغلاق", link: "ربط", unlink: "فك ربط", real: "حقيقي", error: "خطأ", delete: "حذف" };
  const KEY_AR = { metaapi_token: "MetaApi Token", api_key: "API Key", api_secret: "Secret Key", client_id: "Client ID", client_secret: "Client Secret", account_id: "رقم الحساب", login: "رقم الدخول (Login)", password: "كلمة المرور الرئيسية (ليست كلمة المستثمر)", server: "اسم السيرفر كما في رسالة الوسيط (مثل Headway-Real أو FTMO-Server)" };
  function alertsCard(kinds, al, ntfyOn, topic) {
    return `<section class="panel mt"><h2>${ic("bell")} الإشعارات</h2>
        <div class="grid g2">${Object.entries(kinds || {}).map(([k, t]) => sw("al-" + k, (al || {})[k] !== false, esc(t))).join("")}</div>
        ${sw("ntfy-1", !!ntfyOn, "🔔 إشعارات والتطبيق مغلق (تطبيق ntfy المجاني)", "تصل فوراً مثل تيليجرام حتى لو كان Aurivex مغلقاً")}
        ${ntfyOn && topic ? `<div class="notice small mt">ثبّت تطبيق <b>ntfy</b> من Google Play، اضغط + واكتب هذا الاسم كما هو:<div class="num" dir="ltr" style="word-break:break-all;margin:6px 0"><b>${esc(topic)}</b></div>
          <button class="btn sm" data-copy="${esc(topic)}">نسخ الاسم</button> ثم اجعل ntfy «بلا قيود على البطارية» من إعدادات الجوال.</div>` : ""}</section>`;
  }
  function wireAlerts(v) {
    v.querySelectorAll('[data-sw^="al-"], [data-sw^="ntfy-"]').forEach((el) => el.onclick = async (e) => {
      e.stopImmediatePropagation(); const on = el.getAttribute("aria-checked") !== "true"; const k = el.dataset.sw;
      const body = k.startsWith("ntfy") ? { ntfy_push: on } : { alerts: { [k.slice(3)]: on } };
      try { await api("/api/settings", { method: "POST", body }); el.classList.toggle("on", on); el.setAttribute("aria-checked", on); toast(on ? "تم التشغيل" : "تم الإيقاف"); } catch (err) { toast(err.message, 5000); }
    });
    v.querySelectorAll("[data-copy]").forEach((b) => b.onclick = () => { try { navigator.clipboard.writeText(b.dataset.copy); toast("نُسخ"); } catch (_) { toast(b.dataset.copy, 8000); } });
  }

  const cur = (a) => (/^(USC|USX|CENT)$/i.test((a.info || {}).currency || "") ? (x) => fx(x) + " سنت" : (x) => "$" + fx(x));   // cent accounts are not dollars
  function growthCard(g) {
    if (!g) return "";
    const s = g.stats, u = esc(g.unit), money = (x) => `<b class="num" dir="ltr">${fx(x)}</b> ${u}`, IC = { done: "✅", now: "🔵", next: "🟢", locked: "🔒" };
    return `<section class="panel mt growth"><h2 style="margin:0">🌱 خطة نمو الحساب</h2>
      <ol class="stages">${g.stages.map((x) => `<li class="${x.state}"><span class="st-ic">${IC[x.state]}</span><div><b>${esc(x.t)}</b><div class="small muted">${esc(x.d)}</div></div></li>`).join("")}</ol>
      <div class="grid g3 mt small"><div>مخاطرة الصفقة القادمة<br>${money(g.risk_now)}</div><div>كانت في البداية<br>${money(g.risk_start)}</div>
        <div>متوسط الربح اليومي<br><span class="${g.per_day >= 0 ? "up" : "down"}">${money(g.per_day)}</span></div></div>
      <div class="small muted mt">الروبوت يحسب اللوت من رصيدك قبل كل صفقة (${fx(g.risk_pct, 1)}%)، فيكبر مع الربح ويصغر مع الخسارة.${g.goal_day ? ` هدفك ${fx(g.goal_day, 0)} سنت يومياً يساوي <span class="num" dir="ltr">${fx(g.goal_pct, 1)}%</span> من الحساب كل يوم، وهو هدف وليس ضماناً.` : ""}</div>
      <h3 class="mt">شروط الانتقال إلى الحساب الممول</h3>
      ${g.checks.map((c) => `<div class="rk"><span>${c.ok ? "✅" : "⏳"} ${esc(c.t)}</span><span class="small"><b class="num">${esc(c.now)}</b> <span class="muted">· المطلوب ${esc(c.need)}</span></span></div>${c.frac != null ? `<div class="meter"><i class="hi" style="width:${Math.round(c.frac * 100)}%"></i></div>` : ""}`).join("")}
      <div class="small muted mt">${s.trades ? `منذ بدء الخطة: ${s.trades} صفقة حقيقية مغلقة، نسبة الفوز ${pct(s.win_rate)}، والمجموع <span class="num" dir="ltr">${sgn(s.sum_r)}R</span>.` : "لم تُغلق أي صفقة حقيقية منذ بدء الخطة."}</div></section>`;
  }
  VIEWS.accounts = async (v, arg) => {
    if (arg) return accountDetail(v, parseInt(arg, 10));
    const [d, b] = await Promise.all([api("/api/accounts"), api("/api/brokers")]);
    const real = d.real, tr = real.track;
    const card = (a) => { const [st, cls] = ST_AR[a.status] || [a.status, ""]; return `<div class="card acc-card">
        <div class="row-between"><a href="#/accounts/${a.id}"><h2 style="margin:0">${esc(a.name)}</h2></a><span class="tag ${cls}">${st}</span></div>
        <div class="small muted">${esc(a.market_ar)} · ${esc(a.broker_info.name)} · <span class="tag ${a.mode === "live" ? "down" : "brand"}">${MODE_AR[a.mode] || a.mode}</span></div>
        <div class="grid g3 mt small"><div>الرصيد<br><b class="num">${a.balance != null ? cur(a)(a.balance) : "—"}</b></div>
          <div>اليوم<br><b class="num ${a.day_pnl >= 0 ? "up" : "down"}">${cur(a)(a.day_pnl)}</b></div><div>مفتوحة<br><b class="num">${a.open_positions}</b></div></div>
        ${a.error && a.status === "error" ? `<div class="notice warn small mt">${esc(a.error)}</div>` : ""}
        ${a.status === "pending" ? '<div class="notice small mt">⏳ أُرسل للسحابة، يظهر الاتصال خلال دقائق. اسحب للتحديث.</div>' : ""}
        ${a.status === "linking" ? '<div class="notice small mt">⏳ السحابة تشغّل منصة MT5 خاصة بهذا الحساب. أول ربط يأخذ 5 إلى 15 دقيقة، والتطبيق يعيد المحاولة وحده ويرسل لك «متصل ✅»، ثم يبدأ التداول عليه إن طلبت ذلك.</div>' : ""}
        ${sw("sig-" + a.id, a.signals_on, "الحساب مفعّل", "إيقافه يوقف الإشارات والتنفيذ عليه")}
        ${sw("auto-" + a.id, a.auto_on, a.mode === "live" ? "🔴 تنفيذ حقيقي تلقائي" : "تنفيذ تلقائي (تجريبي)", a.mode === "live" ? "يحتاج تفعيل «التداول الحقيقي» أعلاه" : "يفتح الصفقات بنفسه حسب إعداداتك")}
        ${a.status === "pending" ? "" : `<div class="row gap mt"><a class="btn sm" href="#/accounts/${a.id}">التفاصيل</a><button class="btn sm" data-verify="${a.id}">تحقق</button>
          <button class="btn sm" data-rename="${a.id}">تعديل الاسم</button>${a.broker !== "paper" ? `<button class="btn sm" data-relink="${a.id}">تحديث بيانات الربط</button>` : ""}
          <button class="btn sm danger" data-del="${a.id}">حذف</button></div>`}</div>`; };
    const robotOn = d.robot_on !== false, kinds = d.alert_kinds || {}, al = d.alerts || {};
    v.innerHTML = `<section class="panel robot-hero ${robotOn ? "is-on" : ""}">
        <div class="row-between"><div><h2 style="margin:0">${ic("robot", 22)} ${robotOn ? "الروبوت يعمل" : "الروبوت متوقف"}</h2>
          <div class="small">${robotOn ? "يمسح الأسواق كل 5 دقائق من السحابة ويدخل الصفقات على الحسابات التي فعّلت لها التنفيذ التلقائي." : "الإشارات تصلك، لكن الروبوت لا يفتح أي صفقة."}</div></div>
          ${window.AurivexPhone && !window.AurivexPhone.isOwner() ? '<span class="small muted">يشغّله ويوقفه صاحب التطبيق. أنت تتحكم بحساباتك من الأسفل.</span>' : `<button class="btn big ${robotOn ? "danger" : "primary"}" id="robotBtn">${ic(robotOn ? "power" : "bolt", 18)} ${robotOn ? "إيقاف الروبوت" : "تشغيل الروبوت"}</button>`}</div></section>
      <div class="small muted mt">🔔 مفاتيح الإشعارات في «الإعدادات».</div>
      ${growthCard(d.growth)}
      <section class="panel mt ${real.enabled ? "real-on" : ""}">
        <div class="row-between"><div><h2 style="margin:0">${real.enabled ? "🔴 التداول الحقيقي مفعّل لك" : "⚪ التداول الحقيقي مطفأ (الوضع الآمن)"}</h2>
        <div class="small muted">خاص بك وحدك، ولا يؤثر على حساب صديقك. الحسابات التجريبية تعمل دائماً.</div></div>
        <button type="button" role="switch" aria-checked="${real.enabled}" class="sw ${real.enabled ? "on" : ""}" id="realSw"><i></i></button></div>
        <div class="small mt">سجل الإثبات: <b class="num">${tr.closed}</b> إشارة مغلقة من <b class="num">${tr.bar_closed}</b> المطلوبة، والتوقع <b class="num ${tr.expectancy_r >= 0 ? "up" : "down"}">${sgn(tr.expectancy_r)}R</b>
        ${tr.bar_met ? '<span class="tag up">تحقق شرط الإثبات</span>' : '<span class="tag warn">لم يتحقق شرط الإثبات بعد</span>'}</div>
        <div class="small muted">عند التفعيل: حد أقصى ${real.caps.risk_pct}% لكل صفقة و${real.caps.max_open} صفقات مفتوحة، ولا يُقبل أي مفتاح فيه صلاحية سحب.</div></section>
      <div class="row-between mt"><h2 style="margin:0">حساباتي (${d.accounts.length})</h2><button class="btn primary" id="addAcc">+ إضافة حساب</button></div>
      <div class="grid g2 mt">${d.accounts.map(card).join("") || '<div class="card empty">لا حسابات بعد. ابدأ بحساب «تجريبي داخلي»، فهو لا يحتاج أي مفتاح.</div>'}</div>
      <div class="card mt"><h2>🐸 فحص عملة ميم قبل أي شراء</h2><p class="small muted">الشبكة، العقد، السيولة، فخ البيع، الضرائب، والعملات المقلّدة بنفس الرمز. قراءة فقط.</p>
        <form id="mcF" class="row"><input name="q" placeholder="اسم العملة أو رمزها أو عنوان العقد" style="flex:1;min-width:200px" dir="auto"><button class="btn primary">افحص</button></form><div id="mcOut" class="mt"></div></div>
      <div class="card mt"><h2>المنصات المدعومة الآن (بصدق)</h2><div class="table-wrap"><table><tr><th>المنصة</th><th>الأسواق</th><th>الحالة</th><th>ملاحظة</th></tr>
        ${Object.entries(b.brokers).filter(([, x]) => !x.hidden).map(([k, x]) => `<tr><td>${esc(x.name)}</td><td class="small">${x.markets.map((m) => esc(b.markets[m])).join("، ")}</td>
        <td><span class="tag ${x.status === "ready" ? "up" : x.status === "read" || x.status === "beta" ? "brand" : x.status === "blocked" ? "down" : "warn"}">${{ ready: "يعمل", beta: "جاهز، يُتحقق بمفاتيحك", read: "قراءة + حقيقي بالتفعيل", planned: "قريباً", blocked: "مغلق للأمان" }[x.status]}</span></td><td class="small">${esc(x.note)}</td></tr>`).join("")}</table></div></div>
      <div class="notice small mt">⚠️ لا توجد إشارة مضمونة، ونجاح الاختبارات ليس ضماناً للربح. ابدأ تجريبياً، ثم بأصغر حجم.</div>`;
    v.querySelectorAll('[data-sw^="sig-"], [data-sw^="auto-"]').forEach((el) => el.onclick = async () => {
      const [kind, id] = el.dataset.sw.split("-"); const on = el.getAttribute("aria-checked") !== "true";
      try { await api("/api/accounts/" + id, { method: "PATCH", body: kind === "sig" ? { signals_on: on } : { auto_on: on } }); toast(on ? "تم التشغيل" : "تم الإيقاف"); } catch (e) { toast(e.message, 6000); }
      route();
    });
    v.querySelectorAll("[data-verify]").forEach((el) => el.onclick = async () => {
      el.disabled = true; el.textContent = "يتحقق…";
      try { const a = await api(`/api/accounts/${el.dataset.verify}/verify`, { method: "POST" }); toast(a.status === "ready" ? "✅ الاتصال سليم" : (a.error || "لم ينجح التحقق"), 6000); } catch (e) { toast(e.message, 6000); }
      route();
    });
    $("#realSw").onclick = async () => {
      if (real.enabled) { if (!confirm("إيقاف التداول الحقيقي؟ سيتوقف التنفيذ على كل حساباتك الحقيقية فوراً.")) return;
        await api("/api/real", { method: "POST", body: { enabled: false } }); toast("أُوقف التداول الحقيقي"); return route(); }
      const ph = prompt(`تفعيل التداول الحقيقي يعني أن Aurivex قد يفتح صفقات بأموالك الحقيقية.\nالخسارة ممكنة، ولا توجد توصية مضمونة.\n\nللتأكيد اكتب الجملة كما هي:\n${real.phrase}`);
      if (!ph) return;
      try { await api("/api/real", { method: "POST", body: { enabled: true, phrase: ph } }); toast("🔴 فُعّل التداول الحقيقي لك", 5000); } catch (e) { toast(e.message, 7000); }
      route();
    };
    $("#addAcc").onclick = () => addAccount(b);
    v.querySelectorAll("[data-rename]").forEach((el) => el.onclick = async () => {
      const a = d.accounts.find((x) => x.id === +el.dataset.rename); const n = prompt("الاسم الجديد:", a ? a.name : ""); if (!n) return;
      try { await api("/api/accounts/" + el.dataset.rename, { method: "PATCH", body: { name: n } }); toast("تم"); } catch (e) { toast(e.message, 5000); } route();
    });
    v.querySelectorAll("[data-del]").forEach((el) => el.onclick = async () => {
      if (!confirm("حذف هذا الحساب من Aurivex؟ (لا يمس حسابك عند الوسيط، ويبقى السجل)")) return;
      try { await api("/api/accounts/" + el.dataset.del, { method: "DELETE" }); toast("حُذف"); } catch (e) { toast(e.message, 6000); } route();
    });
    v.querySelectorAll("[data-relink]").forEach((el) => el.onclick = () => {
      const a = d.accounts.find((x) => x.id === +el.dataset.relink), x = b.brokers[a.broker] || { needs: [] };
      modal(`<div style="padding:22px 20px"><h2 style="margin-inline-end:44px">تحديث بيانات الربط</h2><form id="rlF" class="form-grid">
        ${x.needs.map((k) => `<label>${KEY_AR[k] || k}<input name="${k}" autocomplete="off" required dir="ltr" ${k === "password" ? 'type="password"' : ""}></label>`).join("")}
        ${(x.optional || []).includes("installer") ? '<label>رابط تحميل MT5 لويندوز من موقع شركتك (اختياري)<input name="installer" autocomplete="off" dir="ltr" inputmode="url" placeholder="https://...5setup.exe"></label>' : ""}
        <button class="btn primary" type="submit">حفظ وتحقق</button></form></div>`);
      $("#rlF").onsubmit = async (e) => { e.preventDefault(); const secret = Object.fromEntries([...new FormData(e.target).entries()].filter(([, val]) => String(val).trim()));
        try { await api(`/api/accounts/${a.id}/link`, { method: "POST", body: { secret } }); closeModal(); toast("أُرسلت مشفّرة، يتحقق الآن", 6000); route(); } catch (err) { toast(err.message, 6000); } };
    });
    if ($("#robotBtn")) $("#robotBtn").onclick = async () => {
      if (robotOn && !confirm("إيقاف الروبوت؟ لن يفتح أي صفقة جديدة حتى تشغّله.")) return;
      try { await api("/api/settings", { method: "POST", body: { robot_on: !robotOn } }); toast(robotOn ? "أُوقف الروبوت" : "شُغّل الروبوت"); } catch (e) { toast(e.message, 5000); }
      route();
    };
    wireAlerts(v);
    $("#mcF").onsubmit = async (e) => {
      e.preventDefault(); const q = new FormData(e.target).get("q"); const out = $("#mcOut"); out.innerHTML = '<div class="small muted">يفحص…</div>';
      try { const r = await api("/api/memecheck?q=" + encodeURIComponent(q)); const t = r.token;
        out.innerHTML = `<div class="notice ${r.verdict === "ok" ? "" : "warn"}"><b>${esc(r.verdict_ar)}</b></div>
          <div class="grid g3 small mt"><div>العملة<br><b>${esc(t.name)} (${esc(t.symbol)})</b></div><div>الشبكة<br><b>${esc(t.chain_ar)}</b></div><div>السيولة<br><b class="num">$${fx(t.liquidity, 0)}</b></div></div>
          <div class="small mt" dir="ltr" style="word-break:break-all">${esc(t.address)}</div>
          <ul class="small mt">${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("") || "<li>لا ملاحظات</li>"}</ul><div class="small muted">${esc(r.note)}</div>`;
      } catch (err) { out.innerHTML = `<div class="notice warn small">${esc(err.message)}</div>`; }
    };
  };

  function addAccount(b) {
    const mk = Object.entries(b.markets).map(([k, t]) => `<option value="${k}">${esc(t)}</option>`).join("");
    modal(`<div style="padding:22px 20px"><h2 style="margin-inline-end:44px">إضافة حساب</h2><form id="accF" class="form-grid">
      <label>اسم الحساب<input name="name" maxlength="40" placeholder="مثلاً: ذهب ديمو"></label>
      <label>السوق<select name="market" id="aMk">${mk}</select></label>
      <label>المنصة<select name="broker" id="aBr"></select></label>
      <label id="aMode" style="display:none">نوع الحساب<select name="mode" id="aMd"></select></label>
      <label id="aBal">الرصيد التجريبي $<input name="balance" type="number" min="100" step="100" value="10000" dir="ltr" inputmode="decimal"></label>
      <div id="aKeys" style="grid-column:1/-1"></div>
      <label id="aAuto" style="grid-column:1/-1;display:flex;gap:8px;align-items:center"><input type="checkbox" name="auto_on" checked style="width:auto">
        <span>🤖 ابدأ التداول عليه تلقائياً بمجرد اتصاله بالسحابة<br><span class="small muted">بنفس إعدادات المخاطرة لحسابك الحالي. الحساب الحقيقي يحتاج أن يكون «التداول الحقيقي» مفعّلاً لك.</span></span></label>
      <div id="aNote" class="small muted" style="grid-column:1/-1"></div>
      <button class="btn primary" type="submit">إضافة وربط بالسحابة</button></form></div>`);
    const fill = () => {
      const m = $("#aMk").value;
      $("#aBr").innerHTML = Object.entries(b.brokers).filter(([, x]) => x.markets.includes(m) && x.status !== "blocked" && !x.hidden)
        .map(([k, x]) => `<option value="${k}" ${x.status === "planned" ? "disabled" : ""}>${esc(x.name)}${x.status === "planned" ? " (قريباً)" : ""}</option>`).join("");
      keys();
    };
    const keys = () => {
      const x = b.brokers[$("#aBr").value] || { needs: [], note: "" };
      $("#aBal").style.display = $("#aBr").value === "paper" ? "" : "none";
      const MD = { paper: "تجريبي داخلي", testnet: "شبكة اختبار (أموال وهمية)", demo: "ديمو أو تحدي شركة تمويل (أموال غير حقيقية)", live: "حقيقي 🔴" };
      $("#aMd").innerHTML = (x.modes || []).map((m) => `<option value="${m}">${MD[m] || m}</option>`).join("");
      $("#aMode").style.display = (x.modes || []).length > 1 ? "" : "none";
      $("#aKeys").innerHTML = x.needs.map((k) => `<label>${KEY_AR[k] || k}<input name="k_${k}" autocomplete="off" required dir="ltr" ${k === "password" ? 'type="password"' : ""} ${k === "login" ? 'inputmode="numeric"' : ""}></label>`).join("") +
        ((x.optional || []).includes("installer") ? `<label>رابط تحميل MT5 لويندوز من موقع شركتك (فقط إذا لم تكن Headway أو Exness أو IC Markets أو XM أو Tradeview أو FundedNext)<input name="k_installer" autocomplete="off" dir="ltr" inputmode="url" placeholder="https://...5setup.exe"></label>` : "") +
        ((x.optional || []).includes("suffix") ? `<details class="small"><summary>خيارات متقدمة (اختياري)</summary><label>لاحقة الرموز عند هذا الوسيط إن وُجدت (مثل .r أو m)<input name="k_suffix" autocomplete="off" dir="ltr" placeholder="اتركها فارغة: Aurivex يعرف الأسماء وحده"></label></details>` : "") +
        (x.needs.length ? '<div class="small muted">🔒 تُشفَّر المفاتيح فوراً ولا تظهر مرة أخرى. لا تعطِ أي مفتاح صلاحية سحب أبداً.</div>' : "");
      $("#aNote").textContent = x.note;
    };
    $("#aMk").onchange = fill; $("#aBr").onchange = keys; fill();
    $("#accF").onsubmit = async (e) => {
      e.preventDefault(); const fd = new FormData(e.target); const secret = {};
      for (const [k, val] of fd.entries()) if (k.startsWith("k_") && String(val).trim()) secret[k.slice(2)] = val;
      try {
        const a = await api("/api/accounts", { method: "POST", body: { name: fd.get("name"), market: fd.get("market"), broker: fd.get("broker"), mode: fd.get("mode") || null,
          balance: fd.get("broker") === "paper" ? parseFloat(fd.get("balance")) : null, secret: Object.keys(secret).length ? secret : null,
          auto_on: fd.get("auto_on") === "on" } });
        closeModal(); toast(a.status === "ready" ? "✅ أُضيف الحساب والاتصال سليم" : (a.error || "أُضيف الحساب"), 6000); route();
      } catch (err) { toast(err.message, 6000); }
    };
  }

  async function accountDetail(v, id) {
    const d = await api(`/api/accounts/${id}/detail`); const a = d.account; const r = a.risk, p = a.prop;
    const info = a.info || {};
    v.innerHTML = `<a href="#/accounts" class="small">→ كل الحسابات</a>
      <div class="grid g4 mt"><div class="card kpi"><div class="label">${esc(a.name)}</div><div class="value num">${a.balance != null ? cur(a)(a.balance) : "—"}</div><div class="sub">${esc(a.broker_info.name)} · ${MODE_AR[a.mode]}</div></div>
        <div class="card kpi"><div class="label">الربح اليوم</div><div class="value num">${cur(a)(d.closed.filter((x) => x.closed_at && x.closed_at > Date.now() / 1000 - 86400).reduce((s, x) => s + (x.pnl || 0), 0))}</div></div>
        <div class="card kpi"><div class="label">صفقات مفتوحة</div><div class="value num">${d.open.length}</div></div>
        <div class="card kpi"><div class="label">آخر تحقق</div><div class="small">${a.verified_at ? new Date(a.verified_at * 1000).toLocaleString("ar-EG-u-nu-latn") : "—"}</div></div></div>
      ${info.balances ? `<div class="card mt"><h2>الأرصدة في المنصة</h2><div class="small">${Object.entries(info.balances).map(([k, x]) => `<span class="tag">${esc(k)}: <b class="num">${fx(x, 6)}</b></span>`).join(" ")}</div></div>` : ""}
      <div class="grid g2 mt"><div class="card"><h2>الصفقات المفتوحة</h2>${d.open.length ? `<div class="table-wrap"><table><tr><th>الأداة</th><th>الاتجاه</th><th>الدخول</th><th>الوقف</th><th>الهدف</th><th>اللوت</th><th></th></tr>
          ${d.open.map((t) => `<tr><td>${esc(t.symbol)}</td><td>${dirTag(t.direction)}</td><td class="num">${px(t.symbol, t.entry)}</td><td class="num down">${px(t.symbol, t.stop)}</td><td class="num up">${px(t.symbol, t.target)}</td><td class="num">${fx(t.lots, 3)}</td><td><button class="btn sm" data-close="${t.id}">إغلاق</button></td></tr>`).join("")}</table></div>` : '<div class="empty small">لا صفقات مفتوحة</div>'}</div>
        <div class="card"><h2>إعدادات المخاطرة لهذا الحساب</h2><div class="form-grid">
          <label>المخاطرة لكل صفقة %<input id="rRp" type="number" step="0.1" min="0.1" max="3" value="${r.risk_pct}"></label>
          <label>أقصى صفقات مفتوحة<input id="rMo" type="number" min="1" max="10" value="${r.max_open}"></label>
          <label>حد الخسارة اليومي %<input id="rDl" type="number" step="0.5" value="${r.daily_loss_pct}"></label>
          <label>أقل جودة للإشارة (0 إلى 100)<input id="rMq" type="number" min="0" max="100" value="${r.min_quality}"></label></div>
          <h3>قواعد Prop Firm الصارمة</h3>${sw("prop", p.enabled, "تفعيل قواعد Prop", "تمنع أي أمر يكسر القواعد، وأي أمر لا يمكن التحقق منه")}
          <div class="form-grid"><label>حد الخسارة اليومي %<input id="pDl" type="number" step="0.5" value="${p.daily_loss_pct}"></label>
          <label>حد الخسارة الكلي %<input id="pMl" type="number" step="0.5" value="${p.max_loss_pct}"></label>
          <label>أقصى لوت للصفقة<input id="pLt" type="number" step="0.1" value="${p.max_lots}"></label>
          <label>منع قبل الأخبار (دقيقة)<input id="pNw" type="number" value="${p.news_block_min}"></label></div>
          <div class="row gap mt"><button class="btn primary" id="saveR">حفظ</button>
          ${a.linked && a.broker !== "paper" ? '<button class="btn" id="unlink">فك الربط</button>' : ""}<button class="btn" id="delAcc">حذف الحساب</button></div></div></div>
      <div class="card mt"><h2>سجل العمليات</h2><div class="table-wrap"><table><tr><th>الوقت</th><th>النوع</th><th>الرسالة</th></tr>
        ${d.log.map((x) => `<tr><td class="small num">${new Date(x.ts * 1000).toLocaleString("ar-EG-u-nu-latn")}</td><td>${esc(LOGK_AR[x.kind] || x.kind)}</td><td class="small ${x.ok ? "" : "down"}">${esc(x.message)}</td></tr>`).join("") || '<tr><td colspan="3" class="muted">لا شيء بعد</td></tr>'}</table></div></div>`;
    let propOn = p.enabled;
    v.querySelectorAll("[data-sw]").forEach((el) => el.onclick = () => { propOn = !propOn; el.classList.toggle("on", propOn); el.setAttribute("aria-checked", propOn); });
    $("#saveR").onclick = async () => {
      try { await api("/api/accounts/" + id, { method: "PATCH", body: { risk: { risk_pct: +$("#rRp").value, max_open: +$("#rMo").value, daily_loss_pct: +$("#rDl").value, min_quality: +$("#rMq").value },
        prop: { enabled: propOn, daily_loss_pct: +$("#pDl").value, max_loss_pct: +$("#pMl").value, max_lots: +$("#pLt").value, news_block_min: +$("#pNw").value } } }); toast("تم الحفظ"); route(); } catch (e) { toast(e.message, 5000); }
    };
    v.querySelectorAll("[data-close]").forEach((el) => el.onclick = async () => {
      if (!confirm("إغلاق هذه الصفقة الآن بسعر السوق؟")) return;
      try { await api(`/api/accounts/${id}/close/${el.dataset.close}`, { method: "POST" }); toast("أُغلقت"); route(); } catch (e) { toast(e.message, 5000); }
    });
    const ul = $("#unlink"); if (ul) ul.onclick = async () => { if (!confirm("فك الربط وحذف المفاتيح؟")) return; await api(`/api/accounts/${id}/unlink`, { method: "POST" }); route(); };
    $("#delAcc").onclick = async () => { if (!confirm("حذف الحساب؟ يبقى سجله محفوظاً.")) return; try { await api("/api/accounts/" + id, { method: "DELETE" }); location.hash = "#/accounts"; } catch (e) { toast(e.message, 5000); } };
  }

  VIEWS.invest = async (v) => {
    const d = await api("/api/invest");
    const pctf = (x) => (x == null ? "—" : (x * 100).toFixed(0) + "%");
    v.innerHTML = `<section class="panel"><h2>${ic("invest")} الاستثمار طويل المدى</h2>
        <p class="small">أصول كبيرة تُشترى للسنوات لا للأيام. الخطة: مبلغ شهري ثابت، ودفعات إضافية عندما يهبط الأصل عن قمته.</p>
        <ol class="small">${d.plan.map((p) => `<li>${esc(p)}</li>`).join("")}</ol></section>
      <div class="grid g2 mt">${d.assets.map((a) => a.error ? `<div class="card"><h3>${badge(a.symbol)} ${esc(a.name_ar)}</h3><div class="small muted">${esc(a.error)}</div></div>` :
        `<div class="card"><div class="row-between"><h3 style="margin:0">${badge(a.symbol)} ${esc(a.name_ar)}</h3><span class="tag ${a.drawdown >= 0.2 ? "up" : a.drawdown >= 0.1 ? "brand" : ""}">${esc(a.zone)}</span></div>
          <div class="grid g3 small mt"><div>السعر<br><b class="num">${px(a.symbol, a.price)}</b></div><div>تحت القمة<br><b class="num ${a.drawdown >= 0.1 ? "down" : ""}">${pctf(a.drawdown)}</b></div><div>سنة<br><b class="num ${a.return_1y >= 0 ? "up" : "down"}">${pctf(a.return_1y)}</b></div></div>
          <div class="bar mt" style="margin-top:8px" title="المسافة عن قمة السنة"><i style="width:${Math.min(100, a.drawdown * 200)}%;background:var(--brand)"></i></div>
          <p class="small mt"><b>الآن:</b> ${esc(a.action)} · ${a.above_ma200 ? "فوق متوسط 200 يوم" : "تحت متوسط 200 يوم (اتجاه هابط، فادخل بدفعات صغيرة)"}</p>
          <p class="small muted">${esc(a.why)}<br>كيف تشتري: ${esc(a.how)}</p><div class="small muted">بيانات ${esc(a.as_of)}</div></div>`).join("")}</div>
      <div class="notice small mt">${esc(d.note)}</div>`;
  };

  VIEWS.paper = async (v) => {
    const p = await api("/api/paper");
    const a = p.account, s = p.stats;
    v.innerHTML = `<div class="grid g4">
        <div class="card kpi"><div class="label">الرصيد</div><div class="value num">$${fx(a.balance)}</div><div class="sub num">البداية $${fx(a.start_balance)}</div></div>
        <div class="card kpi"><div class="label">نسبة الفوز</div><div class="value num">${s.n ? pct(s.win_rate) : "—"}</div><div class="sub">${s.n} صفقة مغلقة</div></div>
        <div class="card kpi"><div class="label">معامل الربح</div><div class="value num">${s.n ? fx(s.profit_factor) : "—"}</div><div class="sub num">التوقع ${s.n ? sgn(s.expectancy) + "R" : "—"}</div></div>
        <div class="card kpi"><div class="label">أقصى تراجع</div><div class="value num">${s.n ? fx(s.max_dd) + "R" : "—"}</div><div class="sub">أطول سلسلة خسائر: ${s.max_consec_losses}</div></div></div>
      ${p.prop ? `<div class="card mt"><h2>وضع تحدي شركات التمويل (Prop Firm)</h2>${p.prop.breached ? '<div class="notice warn mb">تم كسر قاعدة! في التحدي الحقيقي يُغلق الحساب.</div>' : p.prop.warning ? '<div class="notice warn mb">اقتربت من حد الخسارة. خفّف المخاطرة.</div>' : ""}
        <div class="grid g3 small"><div>الخسارة اليومية: <b class="num">$${fx(p.prop.daily_used)}</b> من <b class="num">$${fx(p.prop.daily_limit)}</b><div class="bar mt" style="margin-top:6px"><i style="width:${Math.min(100, (p.prop.daily_used / p.prop.daily_limit) * 100)}%;background:var(--down)"></i></div></div>
        <div>الخسارة الكلية: <b class="num">$${fx(p.prop.max_used)}</b> من <b class="num">$${fx(p.prop.max_limit)}</b><div class="bar" style="margin-top:6px"><i style="width:${Math.min(100, (p.prop.max_used / p.prop.max_limit) * 100)}%;background:var(--down)"></i></div></div>
        <div>الربح: <b class="num">$${fx(p.prop.profit)}</b> من الهدف <b class="num">$${fx(p.prop.target)}</b><div class="bar" style="margin-top:6px"><i style="width:${Math.max(0, Math.min(100, (p.prop.profit / p.prop.target) * 100))}%;background:var(--up)"></i></div></div></div></div>` : ""}
      <div class="grid g2 mt"><div class="card"><h2>الصفقات المفتوحة</h2>${p.open.length ? `<div class="table-wrap"><table><tr><th>الأداة</th><th>الاتجاه</th><th>الدخول</th><th>الوقف</th><th>الهدف</th><th>المخاطرة</th><th></th></tr>
        ${p.open.map((t) => `<tr><td>${esc(t.symbol)}</td><td>${dirTag(t.direction)}</td><td class="num">${px(t.symbol, t.entry)}</td><td class="num down">${px(t.symbol, t.stop)}</td><td class="num up">${px(t.symbol, t.target)}</td><td class="num">$${fx(t.risk_amount)}</td><td><button class="btn sm" data-close="${t.id}">إغلاق</button></td></tr>`).join("")}</table></div>` :
        '<div class="empty small">لا توجد صفقات مفتوحة. افتح أي إشارة نشطة واضغط «نفّذ تجريبياً».</div>'}</div>
        <div class="card"><h2>الإعدادات</h2><div class="form-grid">
          <label>المخاطرة لكل صفقة %<input id="rp" type="number" step="0.1" min="0.1" max="5" value="${a.risk_pct}"></label>
          <label>إعادة الرصيد إلى $<input id="rb" type="number" step="100" min="100" placeholder="${a.start_balance}"></label></div>
          <h3>وضع تحدي التمويل</h3><div class="form-grid">
          <label>تفعيل<select id="pe"><option value="0">لا</option><option value="1" ${a.prop.enabled ? "selected" : ""}>نعم</option></select></label>
          <label>حد الخسارة اليومي %<input id="pd" type="number" step="0.5" value="${a.prop.daily_loss_pct}"></label>
          <label>حد الخسارة الكلي %<input id="pm" type="number" step="0.5" value="${a.prop.max_loss_pct}"></label>
          <label>هدف الربح %<input id="pt" type="number" step="0.5" value="${a.prop.target_pct}"></label></div>
          <button class="btn primary mt" id="saveP">حفظ</button></div></div>
      <div class="card mt pad0"><div style="padding:16px 18px 0"><h2>منحنى الأداء (R)</h2></div><div class="eq-box" id="peq"></div></div>
      <div class="card mt"><h2>الصفقات المغلقة</h2><div class="table-wrap"><table><tr><th>الأداة</th><th>الاتجاه</th><th>الدخول</th><th>الخروج</th><th>النتيجة</th><th>R</th><th>الربح</th></tr>
        ${p.closed.map((t) => `<tr><td>${esc(t.symbol)}</td><td>${dirTag(t.direction)}</td><td class="num">${px(t.symbol, t.entry)}</td><td class="num">${px(t.symbol, t.exit_price)}</td><td>${esc(t.status)}</td><td class="num ${t.r > 0 ? "up" : "down"}">${sgn(t.r)}</td><td class="num ${t.pnl > 0 ? "up" : "down"}">$${fx(t.pnl)}</td></tr>`).join("") || '<tr><td colspan="7" class="muted">لا توجد بعد</td></tr>'}</table></div></div>
      <div class="notice small mt">قاعدة ذهبية: لا تنتقل للحساب الحقيقي قبل 30 صفقة تجريبية على الأقل بتوقع موجب، ثم ابدأ بأصغر حجم ممكن.</div>`;
    const eq = []; let acc = 0; p.closed.slice().reverse().forEach((t) => { acc += t.r || 0; eq.push(acc); });
    if (eq.length > 1) lineChart($("#peq"), eq, cssVar("--brand")); else $("#peq").innerHTML = '<div class="empty small">يظهر المنحنى بعد صفقتين مغلقتين</div>';
    v.querySelectorAll("[data-close]").forEach((b) => b.onclick = async () => {
      const price = prompt("سعر الإغلاق:"); if (!price) return;
      try { await api("/api/paper/close/" + b.dataset.close, { method: "POST", body: { price: parseFloat(price) } }); route(); } catch (e) { toast(e.message); }
    });
    $("#saveP").onclick = async () => {
      const body = { risk_pct: parseFloat($("#rp").value), prop: { enabled: $("#pe").value === "1", daily_loss_pct: parseFloat($("#pd").value), max_loss_pct: parseFloat($("#pm").value), target_pct: parseFloat($("#pt").value) } };
      if ($("#rb").value) { if (!confirm("سيتم أرشفة الصفقات المغلقة وإعادة الرصيد. متابعة؟")) return; body.reset_balance = parseFloat($("#rb").value); }
      try { await api("/api/paper/settings", { method: "POST", body }); toast("تم الحفظ"); route(); } catch (e) { toast(e.message); }
    };
  };

  VIEWS.journal = async (v) => {
    const j = await api("/api/journal");
    const opts = Object.values(state.instruments).map((i) => `<option value="${i.symbol}">${esc(i.name_ar)}</option>`).join("");
    const now = new Date((Date.now() + clockSkew * 1000) - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    v.innerHTML = `<div class="grid g4"><div class="card kpi"><div class="label">صفقات حقيقية</div><div class="value">${j.n}</div></div>
      <div class="card kpi"><div class="label">نسبة الفوز</div><div class="value num">${j.n ? pct(j.win_rate) : "—"}</div></div>
      <div class="card kpi"><div class="label">صافي الربح</div><div class="value num ${j.total_pnl >= 0 ? "up" : "down"}">$${fx(j.total_pnl)}</div></div>
      <div class="card kpi"><div class="label">أكثر خطأ متكرر</div><div class="small" style="margin-top:6px">${Object.entries(j.mistake_counts).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([k, n]) => `${esc(k)} (${n})`).join("<br>") || "لا أخطاء مسجلة 👏"}</div></div></div>
      <div class="card mt"><h2>سجّل صفقة حقيقية</h2><p class="small muted">Aurivex لا يتصل بحسابك ولا ينفذ صفقات. سجّل صفقاتك هنا يدوياً ليحللها كاشف الأخطاء.</p>
      <form id="jf" class="form-grid">
        <label>الأداة<select name="symbol">${opts}</select></label>
        <label>الاتجاه<select name="direction"><option value="1">شراء</option><option value="-1">بيع</option></select></label>
        <label>الدخول<input name="entry" type="number" step="any" required></label>
        <label>الوقف<input name="stop" type="number" step="any"></label>
        <label>الهدف<input name="target" type="number" step="any"></label>
        <label>الخروج<input name="exit" type="number" step="any"></label>
        <label>اللوت<input name="lots" type="number" step="any"></label>
        <label>المخاطرة %<input name="risk_pct" type="number" step="0.1"></label>
        <label>وقت الفتح<input name="opened_at" type="datetime-local" value="${now}" required></label>
        <label>وقت الإغلاق<input name="closed_at" type="datetime-local"></label>
        <label>الربح/الخسارة $<input name="pnl" type="number" step="any"></label>
        <label>رقم الإشارة (اختياري)<input name="signal_id"></label>
        <label style="grid-column:1/-1">ملاحظات ومشاعرك وقت الصفقة<textarea name="notes" rows="2"></textarea></label>
        <button class="btn primary" type="submit">حفظ وتحليل</button></form></div>
      <div class="card mt pad0 table-wrap"><table><tr><th>الوقت</th><th>الأداة</th><th>الاتجاه</th><th>الدخول</th><th>الخروج</th><th>الربح</th><th>أخطاء مكتشفة</th><th></th></tr>
        ${j.rows.map((r) => `<tr><td class="small">${esc(r.opened_at.replace("T", " "))}</td><td>${esc(r.symbol)}</td><td>${dirTag(r.direction)}</td><td class="num">${px(r.symbol, r.entry)}</td><td class="num">${r.exit != null ? px(r.symbol, r.exit) : "—"}</td>
          <td class="num ${r.pnl > 0 ? "up" : r.pnl < 0 ? "down" : ""}">${r.pnl != null ? "$" + fx(r.pnl) : "—"}</td><td class="small">${r.mistakes.map((m) => `<div class="down">• ${esc(m)}</div>`).join("") || '<span class="up">✓ نظيفة</span>'}</td>
          <td><button class="btn sm" data-del="${r.id}">حذف</button></td></tr>`).join("") || '<tr><td colspan="8" class="muted">لا توجد صفقات مسجلة</td></tr>'}</table></div>`;
    $("#jf").onsubmit = async (e) => {
      e.preventDefault();
      const fd = Object.fromEntries(new FormData(e.target));
      const body = { symbol: fd.symbol, direction: parseInt(fd.direction), opened_at: fd.opened_at, closed_at: fd.closed_at || null, signal_id: fd.signal_id || null, notes: fd.notes || null };
      ["entry", "stop", "target", "exit", "lots", "risk_pct", "pnl"].forEach((k) => (body[k] = fd[k] === "" ? null : parseFloat(fd[k])));
      try { const r = await api("/api/journal", { method: "POST", body }); toast(r.mistakes.length ? "أخطاء: " + r.mistakes.length : "صفقة نظيفة ✓", 3500); route(); } catch (err) { toast(err.message); }
    };
    v.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => { if (confirm("حذف هذه الصفقة؟")) { await api("/api/journal/" + b.dataset.del, { method: "DELETE" }); route(); } });
  };

  VIEWS.lab = async (v) => {
    const d = await api("/api/lab");
    const st = d.state;
    let only = "passed";
    const draw = () => {
      const rows = d.rows.filter((r) => only === "all" || r.passed);
      v.innerHTML = `<div class="notice mb">كل استراتيجية تُختبر على كل سوق بطريقة <b>walk-forward</b>: تُختار الإعدادات من الماضي فقط، ثم تُختبر على فترة لاحقة لم ترها. تُحتسب التكاليف، وإذا لمس السعر الوقف والهدف في نفس الشمعة تُحسب خسارة. <b>لا تُنشر إشارة إلا من استراتيجية اجتازت البوابة:</b> 30 صفقة على الأقل، ومعامل ربح 1.15 أو أكثر، وتوقع موجب.</div>
        <div class="row spread mb"><div class="tabs" style="margin:0"><button data-o="passed" class="${only === "passed" ? "on" : ""}">المجتازة (${d.rows.filter((r) => r.passed).length})</button><button data-o="all" class="${only === "all" ? "on" : ""}">الكل (${d.rows.length})</button></div>
        <div class="row">${st.running ? `<span class="tag warn">يعمل: ${st.done}/${st.total} ${esc(st.current)}</span>` : ""}
        <select id="obj" style="width:auto"><option value="precision">أولوية الدقة (نسبة فوز أعلى)</option><option value="expectancy">أولوية الربح (توقع أعلى)</option></select>
        <button class="btn" id="runLab" ${st.running ? "disabled" : ""}>أعد الاختبار</button></div></div>
        <div class="card pad0 table-wrap"><table><thead><tr><th>الدرجة</th><th>الأداة</th><th>الإطار</th><th>الاستراتيجية</th><th>الصفقات</th><th>نسبة الفوز (95%)</th><th>معامل الربح</th><th>التوقع</th><th>أقصى تراجع</th><th>الهدف</th></tr></thead><tbody>
        ${rows.map((r) => `<tr class="click" data-key="${esc(r.key)}"><td><span class="grade ${esc(r.grade)}">${esc(r.grade)}</span></td><td>${esc(r.name_ar)}</td><td>${esc(r.timeframe)}</td><td>${esc(r.strategy_ar)}</td>
          <td class="num">${r.stats.n}</td><td class="num">${pct(r.stats.win_rate)} <span class="faint">${pct(r.stats.wr_low)}–${pct(r.stats.wr_high)}</span></td>
          <td class="num">${fx(r.stats.profit_factor)}</td><td class="num ${r.stats.expectancy > 0 ? "up" : "down"}">${sgn(r.stats.expectancy)}R</td><td class="num">${fx(r.stats.max_dd, 1)}R</td>
          <td class="num">${r.live_params ? r.live_params.r_target + "R" : "—"}</td></tr>`).join("") || `<tr><td colspan="10" class="empty">${st.running ? "الاختبار يعمل…" : "لا توجد نتائج"}</td></tr>`}</tbody></table></div>
        <p class="small muted mt">الدرجة A: معامل ربح 1.5+ ودلالة إحصائية قوية. B: جيد. C: اجتاز البوابة بالكاد. X: مرفوض. النتائج السابقة لا تضمن المستقبل.</p>`;
      $("#obj").value = (d.rows[0] && d.rows[0].objective) || "precision";
      v.querySelectorAll("[data-o]").forEach((b) => b.onclick = () => { only = b.dataset.o; draw(); });
      v.querySelectorAll("[data-key]").forEach((tr) => tr.onclick = () => openLab(tr.dataset.key, d.strategies));
      $("#runLab").onclick = async () => { await api("/api/lab/run", { method: "POST", body: { objective: $("#obj").value } }); toast("بدأ الاختبار. يستغرق عدة دقائق."); setTimeout(route, 1500); };
    };
    draw();
  };
  async function openLab(key, strategies) {
    const r = await api("/api/lab/detail?key=" + encodeURIComponent(key));
    const s = r.stats, [sym, tf, strat] = key.split("|");
    const checks = { min_trades: "30 صفقة على الأقل", profit_factor: "معامل ربح ≥ 1.15", expectancy: "توقع ≥ 0.05R", beats_breakeven: "نسبة الفوز تتجاوز نقطة التعادل" };
    modal(`<div class="row mb"><span class="grade ${esc(r.grade)}">${esc(r.grade)}</span><h2 style="margin:0">${esc(strategies[strat].name_ar)} · ${esc(sym)} · ${esc(tf)}</h2></div>
      <p class="muted">${esc(strategies[strat].idea_ar)}</p>
      <div class="grid g4 small mb"><div>الصفقات<br><b class="num">${s.n}</b></div><div>نسبة الفوز<br><b class="num">${pct(s.win_rate)}</b></div><div>التعادل عند<br><b class="num">${pct(s.breakeven_wr)}</b></div><div>معامل الربح<br><b class="num">${fx(s.profit_factor)}</b></div>
      <div>التوقع<br><b class="num">${sgn(s.expectancy, 3)}R</b></div><div>شارب (لكل صفقة)<br><b class="num">${fx(s.sharpe)}</b></div><div>أقصى تراجع<br><b class="num">${fx(s.max_dd, 1)}R</b></div><div>p-value<br><b class="num">${fx(s.p_value, 3)}</b></div></div>
      <div class="card pad0 mb"><div class="eq-box" id="leq"></div></div>
      <h3>بوابة التحقق</h3>${Object.entries(r.gate.checks).map(([k, ok]) => `<div class="vote"><span class="v ${ok ? "up" : "down"}">${ok ? "✓" : "✕"}</span><div>${checks[k]}</div></div>`).join("")}
      <p class="small muted">فترة الاختبار خارج العينة: ${dt(r.period[0])} → ${dt(r.period[1])}. الإعدادات الحالية: ${r.live_params ? `الهدف ${r.live_params.r_target}R، الوقف ×${r.live_params.sl_mult}` : "—"}</p>`);
    if (r.equity.length > 1) lineChart($("#leq"), r.equity, r.stats.expectancy > 0 ? cssVar("--up") : cssVar("--down"));
  }

  VIEWS.notrade = async (v) => {
    const rows = await api("/api/notrade");
    v.innerHTML = `<div class="notice mb">هنا الفرص التي ظهرت لكن <b>رفضها فريق الوكلاء</b>. عدم الدخول قرار حماية: أفضل صفقة أحياناً هي التي لا تفتحها.</div>
      <div class="grid g2">${rows.map((r) => `<div class="card"><div class="row spread"><div class="row">${dirTag(r.direction)}<b>${esc(r.name_ar)}</b><span class="muted small">${esc(r.timeframe)} · ${esc(r.strategy_ar)}</span></div><span class="tag">اتفاق ${pct(r.score)}</span></div>
        ${r.data.blocked_by.length ? `<div class="small down mt" style="margin-top:8px">أوقفها: ${r.data.blocked_by.map(esc).join("، ")}</div>` : ""}
        <ul class="small muted" style="padding-inline-start:18px;margin-bottom:0">${r.data.disagree.map((x) => `<li>${esc(x.name_ar)}: ${esc(x.reason)}</li>`).join("")}</ul>
        <div class="faint small">${dt(r.bar_time)}</div></div>`).join("") || '<div class="card empty"><b>لا توجد فرص مرفوضة بعد</b></div>'}</div>`;
  };

  VIEWS.risk = async (v) => {
    const opts = Object.values(state.instruments).map((i) => `<option value="${i.symbol}">${esc(i.name_ar)}</option>`).join("");
    v.innerHTML = `<div class="grid g2"><div class="card"><h2>حاسبة حجم الصفقة</h2><form id="sz" class="form-grid">
        <label>الأداة<select name="symbol">${opts}</select></label><label>رصيد الحساب $<input name="balance" type="number" value="1000" step="any" required></label>
        <label>المخاطرة %<input name="risk_pct" type="number" value="1" step="0.1" required></label><label>الدخول<input name="entry" type="number" step="any" required></label>
        <label>الوقف<input name="stop" type="number" step="any" required></label><button class="btn primary">احسب</button></form><div id="szr" class="mt"></div></div>
      <div class="card"><h2>حاسبة خطر الإفلاس</h2><p class="small muted">محاكاة مونت كارلو لـ 4000 حساب × 500 صفقة: ما احتمال أن تخسر 20% أو 50% من حسابك بطريقتك الحالية؟</p><form id="rr" class="form-grid">
        <label>نسبة الفوز %<input name="wr" type="number" value="55" step="1" required></label><label>متوسط الربح (R)<input name="aw" type="number" value="1" step="0.1" required></label>
        <label>متوسط الخسارة (R)<input name="al" type="number" value="1" step="0.1" required></label><label>المخاطرة لكل صفقة %<input name="rp" type="number" value="2" step="0.5" required></label>
        <button class="btn primary">احسب</button></form><div id="rrr" class="mt"></div></div></div>`;
    $("#sz").onsubmit = async (e) => {
      e.preventDefault(); const f = Object.fromEntries(new FormData(e.target));
      try { const r = await api("/api/risk/size", { method: "POST", body: { symbol: f.symbol, balance: +f.balance, risk_pct: +f.risk_pct, entry: +f.entry, stop: +f.stop } });
        $("#szr").innerHTML = r.error ? `<p class="err">${esc(r.error)}</p>` : `<div class="grid g3"><div class="kpi"><div class="label">مبلغ المخاطرة</div><div class="value num">$${fx(r.risk_amount)}</div></div><div class="kpi"><div class="label">اللوت</div><div class="value num">${fx(r.lots, 3)}</div></div><div class="kpi"><div class="label">الوحدات</div><div class="value num">${fx(r.units, 2)}</div></div></div><p class="small muted">${esc(r.note)}</p>`;
      } catch (err) { toast(err.message); }
    };
    $("#rr").onsubmit = async (e) => {
      e.preventDefault(); const f = Object.fromEntries(new FormData(e.target));
      try { const r = await api("/api/risk/ruin", { method: "POST", body: { win_rate: f.wr / 100, avg_win_r: +f.aw, avg_loss_r: +f.al, risk_pct: +f.rp } });
        $("#rrr").innerHTML = `<div class="grid g3"><div class="kpi"><div class="label">خسارة 20%</div><div class="value num ${r.p_lose_20 > 0.3 ? "down" : ""}">${pct(r.p_lose_20, 1)}</div></div><div class="kpi"><div class="label">خسارة 50%</div><div class="value num ${r.p_lose_50 > 0.05 ? "down" : "up"}">${pct(r.p_lose_50, 1)}</div></div><div class="kpi"><div class="label">التوقع لكل صفقة</div><div class="value num ${r.expectancy_r > 0 ? "up" : "down"}">${sgn(r.expectancy_r)}R</div></div></div>
          <p class="small ${r.expectancy_r <= 0 ? "down" : "muted"}">${r.expectancy_r <= 0 ? "توقعك سالب: على المدى الطويل ستخسر مهما كانت إدارة رأس المال." : "خفّض المخاطرة لكل صفقة حتى يقترب خطر خسارة 50% من الصفر."}</p>`;
      } catch (err) { toast(err.message); }
    };
  };

  VIEWS.ledger = async (v) => {
    const d = await api("/api/ledger");
    setTimeout(() => { if (!window.AurivexPhone && !v.querySelector("#ledPrint")) v.insertAdjacentHTML("afterbegin", '<div class="row mb"><a class="btn" id="ledPrint" href="/api/ledger/print" target="_blank">تصدير السجل PDF (طباعة)</a></div>'); }, 0);
    const t = d.track_record;
    v.innerHTML = `<div class="grid g3"><div class="card kpi"><div class="label">سلامة السجل</div><div class="value ${d.verify.ok ? "up" : "down"}">${d.verify.ok ? "✓ سليم" : "✕ تم العبث"}</div><div class="sub">${d.verify.entries} قيد مختوم</div></div>
      <div class="card kpi"><div class="label">نسبة الفوز الحقيقية (بعد النشر)</div><div class="value num">${t.n ? pct(t.win_rate) : "—"}</div><div class="sub">${t.n} إشارة مغلقة</div></div>
      <div class="card kpi"><div class="label">صافي النتيجة</div><div class="value num ${t.total_r >= 0 ? "up" : "down"}">${sgn(t.total_r)}R</div><div class="sub">معامل الربح ${t.n ? fx(t.profit_factor) : "—"}</div></div></div>
      <section class="panel mt"><h2>${ic("target")} هل تقييم الجودة صادق؟</h2><div id="calib" class="muted">…</div></section>
      <h2 class="mt">شريط الدمغات</h2><div class="stamps strip">${d.entries.filter((e) => e.kind === "signal").slice(0, 40).map((e) => {
        const out = d.entries.find((x) => x.kind === "outcome" && x.ref === e.ref);
        const sg = { id: e.ref, ledger_hash: e.hash, grade: e.payload.grade, published_at: e.created_at, status: out ? "CLOSED" : "ACTIVE", outcome: out && out.payload.outcome };
        return `<button class="stamp-btn" data-sig="${esc(e.ref)}">${hallmark(sg, 58)}<span class="num">${esc(e.payload.symbol)}</span></button>`;
      }).join("") || '<p class="muted">السجل فارغ. أول إشارة تُختم هنا قبل نتيجتها.</p>'}</div>
      <div class="notice mt">كل إشارة تُختم بـ SHA-256 مرتبط بالختم الذي قبله <b>قبل</b> معرفة النتيجة. تعديل أي قيد قديم يكسر السلسلة كلها، فلا أحد يستطيع تجميل النتائج، ولا نحن.</div>
      <div class="card mt pad0 table-wrap"><table><tr><th>#</th><th>النوع</th><th>المحتوى</th><th>الختم</th></tr>
      ${d.entries.map((e) => `<tr><td class="num">${e.seq}</td><td>${e.kind === "signal" ? '<span class="tag brand">إشارة</span>' : '<span class="tag">نتيجة</span>'}</td>
        <td class="small">${e.kind === "signal" ? `${dirWord(e.payload.direction)} ${esc(e.payload.symbol)} ${esc(e.payload.timeframe)} @ ${esc(e.payload.entry)}` : `${esc(e.payload.status)} ${esc(e.payload.outcome)} ${sgn(e.payload.r)}R`}</td>
        <td><div class="hash">${esc(e.hash.slice(0, 24))}…</div></td></tr>`).join("") || '<tr><td colspan="4" class="muted">السجل فارغ. يبدأ مع أول إشارة.</td></tr>'}</table></div>`;
    bindSignalClicks(v);
    api("/api/calibration").then((c) => {
      const el = $("#calib"); if (!el) return;
      el.innerHTML = c.closed ? `<p class="small">نقارن نسبة الفوز المتوقعة من المختبر بالنتيجة الحقيقية بعد النشر. الفرق الكبير يعني أن الاستراتيجية تحتاج مراجعة.</p>
        <div class="table-wrap"><table><tr><th>الفئة</th><th>إشارات مغلقة</th><th>المتوقع</th><th>الحقيقي</th><th>صافي</th></tr>
        ${c.rows.map((r) => `<tr><td>${esc(r.name_ar)}</td><td class="num">${r.n}</td><td class="num">${pct(r.expected)}</td><td class="num ${r.expected != null && r.actual < r.expected - 0.1 ? "down" : "up"}">${pct(r.actual)}</td><td class="num">${sgn(r.total_r)}R</td></tr>`).join("")}</table></div>`
        : "<p>تظهر المقارنة بعد أن تُغلق أول الإشارات. الحكم الحقيقي يحتاج 100 إشارة على الأقل.</p>";
    }).catch(() => {});
  };

  document.addEventListener("click", async (ev) => {
    if (!ev.target.closest || !ev.target.closest("#scanNow")) return;
    try { await api("/api/engine/scan", { method: "POST" }); toast("بدأ المسح الآن"); } catch (err) { toast(err.message, 5000); }
  });
  VIEWS.settings = async (v) => {
    const e = await api("/api/engine");
    const sc = e.state.scan, va = e.state.validation;
    let acc = {}; try { acc = await api("/api/accounts"); } catch (_) {}
    v.innerHTML = `${alertsCard(acc.alert_kinds, acc.alerts, acc.ntfy_push, acc.ntfy_topic)}<div class="grid g2 mt"><div class="card"><h2>المحرك</h2>
        <p>آخر مسح: <b>${sc.last_cycle ? ago(sc.last_cycle) : "لم يكتمل بعد"}</b> · المدة ${sc.last_duration ?? "—"} ث · كل ${Math.round(e.scan_interval / 60)} دقائق</p>
        <p>المختبر: ${va.running ? `يختبر الآن (${va.done}/${va.total})` : `جاهز ✓${va.finished_at ? ` · آخر اختبار شامل ${ago(va.finished_at)}` : ""}`}${va.errors ? ` · ${va.errors} أخطاء` : ""}</p>
        <p class="small muted">الماسح الأساسي هو السحابة: كل 5 دقائق، والكمبيوتر شغّال أو مطفأ. وهذا الكمبيوتر يمسح أيضاً لشاشته.</p>
        <div class="row"><button class="btn primary" id="scanNow">${ic("radar", 16)} امسح الآن</button></div>
        ${Math.abs(e.clock_offset || 0) > 120 ? `<p class="small" style="color:var(--warn)">ساعة هذا الكمبيوتر متأخرة ${Math.round(Math.abs(e.clock_offset) / 60)} دقيقة. Aurivex يستعمل الوقت الحقيقي من الإنترنت، ولتصحيح ساعة ويندوز نفسها شغّل «إصلاح ساعة الجهاز» من مجلد Aurivex على سطح المكتب.</p>` : ""}
        ${sc.errors && sc.errors.length ? `<p class="small down">${sc.errors.map(esc).join("<br>")}</p>` : ""}
        <button class="btn" id="scanNow" ${sc.running ? "disabled" : ""}>امسح الأسواق الآن</button></div>
      <div class="card"><h2>المظهر والحساب</h2><form id="profF" class="row mb"><input name="display" maxlength="40" value="${esc(state.user.display || "")}" aria-label="اسمك" style="max-width:200px"><button class="btn sm">حفظ الاسم</button></form><div class="row"><button class="btn" id="tDark">داكن (سبَج)</button><button class="btn" id="tLight">فاتح (عاجي)</button></div>
        <p class="small muted mt">تنبيهات تيليجرام: ${e.telegram ? '<span class="up">مفعّلة</span>' : "غير مفعّلة بعد. اربط بوتك من «التشغيل والتنبيهات» ← «الإشعارات على جوالك (تيليجرام)»."}</p>
        <p class="small muted">التثبيت على الجوال: افتح الرابط في المتصفح ثم اختر «إضافة إلى الشاشة الرئيسية».</p>
        <button class="btn" id="logout">تسجيل الخروج</button></div></div>
      <div class="grid g2 mt"><div class="card"><h2>الحسابات</h2><div id="ulist" class="small muted mb">…</div>
        <h3>إضافة حساب صديقك</h3><form id="addU" class="form-grid">
          <label>اسمه<input name="display" maxlength="40"></label>
          <label>اسم المستخدم<input name="username" dir="ltr" required></label>
          ${window.AurivexPhone ? '<p class="small muted">اسم المستخدم بالإنجليزية بلا مسافات (مثل sami). بعد 5 دقائق يفتح صديقك التطبيق على جواله ويختار اسمه.</p>' : '<label>كلمة مرور مؤقتة<input name="password" type="password" dir="ltr" minlength="8" required autocomplete="new-password"></label>'}
          <button class="btn primary">إضافة</button></form></div>
      <div class="card"><h2>تغيير كلمة المرور</h2><form id="pwF" class="form-grid">
          <label>الحالية<input name="current" type="password" dir="ltr" required autocomplete="current-password"></label>
          <label>الجديدة (8+)<input name="new" type="password" dir="ltr" minlength="8" required autocomplete="new-password"></label>
          <button class="btn primary">تغيير</button></form></div></div>
      <div class="notice warn mt small">Aurivex أداة تحليل شخصية، وليست مستشاراً مالياً مرخصاً. لا تنفذ صفقات آلياً. كل قرار تداول حقيقي مسؤوليتك، ولا تخاطر بمال لا تتحمل خسارته.</div>
      <p class="faint small mt">الرسوم البيانية: TradingView Lightweight Charts™ (رخصة Apache 2.0) · <a href="https://www.tradingview.com/" target="_blank" rel="noopener">tradingview.com</a></p>`;
    wireAlerts(v);
    $("#profF").onsubmit = async (ev) => { ev.preventDefault(); const d = new FormData(ev.target).get("display"); try { await api("/api/profile", { method: "POST", body: { display: d } }); state.user.display = d; $("#who").textContent = d; toast("تم حفظ الاسم"); } catch (err) { toast(err.message); } };
    $("#scanNow").onclick = async () => { await api("/api/engine/scan", { method: "POST" }); toast("بدأ المسح"); };
    $("#tDark").onclick = () => { document.documentElement.setAttribute("data-theme", "dark"); localStorage.setItem("aurivex-theme", "dark"); };
    $("#tLight").onclick = () => { document.documentElement.setAttribute("data-theme", "light"); localStorage.setItem("aurivex-theme", "light"); };
    $("#logout").onclick = async () => { await api("/api/logout", { method: "POST" }); showLogin(); };
    const us = await api("/api/users");
    $("#ulist").innerHTML = us.map((x) => `• ${esc(x.display || x.username)} <span class="num faint">(${esc(x.username)})</span>`).join("<br>");
    $("#addU").onsubmit = async (ev) => {
      ev.preventDefault(); const f = Object.fromEntries(new FormData(ev.target));
      try { const r = await api("/api/users", { method: "POST", body: { username: f.username, display: f.display || null, password: f.password || "" } }); if (!r.queued) toast("تمت إضافة الحساب. أعطِ صديقك اسم المستخدم وكلمة المرور."); route(); } catch (err) { toast(err.message, 4000); }
    };
    $("#pwF").onsubmit = async (ev) => {
      ev.preventDefault(); const f = Object.fromEntries(new FormData(ev.target));
      try { await api("/api/password", { method: "POST", body: f }); toast("تم تغيير كلمة المرور"); ev.target.reset(); } catch (err) { toast(err.message, 4000); }
    };
  };

  // ------------------------------------------------------------ boot
  function showLogin() { $("#app").classList.add("hidden"); $("#setup").classList.add("hidden"); $("#login").classList.remove("hidden"); }
  function showSetup() { $("#app").classList.add("hidden"); $("#login").classList.add("hidden"); $("#setup").classList.remove("hidden"); }
  $("#setupForm").onsubmit = async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    $("#setupErr").textContent = "";
    if (f.password !== f.password2) { $("#setupErr").textContent = "كلمتا المرور غير متطابقتين"; return; }
    if (!/^[A-Za-z0-9_.-]{3,30}$/.test(f.username)) { $("#setupErr").textContent = "اسم المستخدم: من 3 إلى 30 حرفاً إنجليزياً أو رقماً، بلا مسافات"; return; }
    try { await api("/api/setup", { method: "POST", body: { username: f.username, display: f.display || null, password: f.password } }); boot(); }
    catch (err) { $("#setupErr").textContent = err.message; }
  };
  $("#loginForm").onsubmit = async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    $("#loginErr").textContent = "";
    try { await api("/api/login", { method: "POST", body: f }); boot(); }
    catch (err) { $("#loginErr").textContent = err.message === "auth" ? "اسم المستخدم أو كلمة المرور غير صحيحة" : err.message; }
  };
  async function engineBadge() {
    try {
      const e = await api("/api/engine");
      const busy = e.state.scan.running || e.state.validation.running;
      $("#engineBadge").innerHTML = `<span class="dot ${busy ? "busy" : ""}"></span>${e.state.validation.running ? `المختبر ${e.state.validation.done}/${e.state.validation.total}` : e.state.scan.running ? "يمسح الأسواق…" : "المحرك يعمل"}
        <div class="faint">آخر مسح ${e.state.scan.last_cycle ? ago(e.state.scan.last_cycle) : "—"}</div>`;
      if (e.clock_offset != null) clockSkew = e.clock_offset; state.now = realNow();
      $("#clock").textContent = new Date(state.now * 1000).toISOString().slice(11, 16) + " UTC";
    } catch (_) {}
  }
  async function boot() {
    let st;
    try { st = await fetch("/api/status", { cache: "no-store" }).then((r) => r.json()); clockSkew = +st.clock_offset || 0; }
    catch (_) {
      // server not up yet (just started, or the black window was closed): say so and retry
      document.body.insertAdjacentHTML("beforeend", '<div id="offline" class="login"><div class="login-card" style="text-align:center"><div class="logo" dir="ltr">AURIVEX</div><p>جارٍ الاتصال بمحرك Aurivex…</p><p class="muted small">إذا طال الانتظار، تأكد أن نافذة Aurivex السوداء مفتوحة، أو شغّل الاختصار من سطح المكتب.</p></div></div>');
      setTimeout(() => location.reload(), 3000);
      return;
    }
    const desk = /desk=([A-Za-z0-9_-]{20,200})/.exec(location.hash);
    if (desk) {
      history.replaceState(null, "", location.pathname + "#/home");
      try { await fetch("/api/desktop-login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: desk[1] }), credentials: "same-origin" }); } catch (_) {}
      st = await fetch("/api/status", { cache: "no-store" }).then((r) => r.json());
    }
    document.body.classList.toggle("is-desktop", !!st.desktop);
    if (!st.has_users) { showSetup(); return; }
    try { state.user = await api("/api/me"); } catch (_) { return; }
    const ins = await api("/api/instruments");
    ins.forEach((i) => (state.instruments[i.symbol] = i));
    $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
    $("#who").textContent = state.user.display || state.user.username;
    buildNav(); engineBadge(); setInterval(engineBadge, 30000);
    try { state.settings = (await api("/api/settings")).settings; } catch (_) {}
    scannerPill(); $("#scanPill").onclick = () => (location.hash = "#/control");
    pollAlerts(); setInterval(pollAlerts, 12000);
    document.addEventListener("click", () => { if (chime.ctx && chime.ctx.state === "suspended") chime.ctx.resume(); }, { once: true });
    route();
  }
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  boot();
})();
