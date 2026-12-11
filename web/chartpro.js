/* Aurivex Analysis Chart (shared by the desktop app and the phone app).
   ChartPro.mount(el, {symbol, tf, load, quote, instruments, theme, onSymbol, compact})
     load(symbol, tf)  -> Promise<{candles, signals}>
     quote(symbol)     -> Promise<price|null>   (live last price, optional)
   Features: every timeframe, candles + volume, overlay indicators (EMA 20/50/200, Bollinger, VWAP,
   Supertrend, Ichimoku), oscillator panes (RSI, MACD, Stochastic), drawing tools (horizontal line,
   trend line, saved per market), Aurivex signals (markers + Entry/SL/TP1/TP2 lines), live last price. */
(function (root) {
  "use strict";
  const TFS = [["1m", "1د"], ["5m", "5د"], ["15m", "15د"], ["30m", "30د"], ["1h", "1س"], ["4h", "4س"], ["1d", "يوم"], ["1w", "أسبوع"]];
  const TF_SEC = { "1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800 };
  const OVERLAYS = [["ema", "EMA 20/50/200"], ["bb", "بولينجر"], ["vwap", "VWAP"], ["st", "سوبر ترند"], ["ichi", "إيشيموكو"], ["vol", "الحجم"], ["sig", "إشارات Aurivex"], ["sess", "جلسات لندن ونيويورك"]];
  const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
  const OSCS = [["rsi", "RSI"], ["macd", "MACD"], ["stoch", "ستوكاستك"]];
  const LS = "aurivex-chartpro";
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || "#999";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const load = () => { try { return JSON.parse(localStorage.getItem(LS)) || {}; } catch (_) { return {}; } };
  const save = (o) => localStorage.setItem(LS, JSON.stringify(o));

  function mount(el, opts) {
    const I = root.AurivexIndicators, LC = root.LightweightCharts;
    const prefs = Object.assign({ tf: opts.tf || "1h", on: { ema: true, vol: true, sig: true, rsi: true }, draw: {} }, load());
    let symbol = opts.symbol, tf = opts.tf || prefs.tf, data = null, mode = null, pendingTrend = null, live = null, destroyed = false, cmpSym = "";
    const charts = [];
    const dec = () => ((opts.instruments || {})[symbol] || {}).decimals ?? 2;

    el.innerHTML = `<div class="cp">
      <div class="cp-bar">
        <div class="cp-tf" role="tablist">${TFS.map(([v, t]) => `<button data-tf="${v}" class="${v === tf ? "on" : ""}">${t}</button>`).join("")}</div>
        <div class="cp-tools">
          <button data-draw="h" title="خط أفقي">─ أفقي</button><button data-draw="t" title="خط اتجاه">╱ اتجاه</button><button data-draw="f" title="فيبوناتشي">φ فيبو</button>
          <button data-draw="a" title="تنبيه سعر">🔔 تنبيه</button><select class="cp-cmp" title="قارن بسوق آخر"><option value="">قارن…</option>${Object.keys(opts.instruments || {}).map((k) => `<option value="${k}">${esc(((opts.instruments || {})[k] || {}).name_ar || k)}</option>`).join("")}</select>
          <button data-draw="x" title="مسح الرسم">مسح</button><button data-ind="1" class="cp-ind-btn">المؤشرات ▾</button></div>
      </div>
      <div class="cp-ind hidden">${OVERLAYS.concat(OSCS).map(([k, t]) => `<label><input type="checkbox" data-k="${k}" ${prefs.on[k] ? "checked" : ""}> ${t}</label>`).join("")}</div>
      <div class="cp-head"><b class="cp-px num">—</b><span class="cp-chg num"></span><span class="cp-hint"></span></div>
      <div class="cp-main"></div><div class="cp-osc"></div>
      <div class="cp-legend"></div></div>`;
    const $ = (s) => el.querySelector(s);

    // tiny meme-coin prices on the price scale: 0.000001860 -> 0.0₅1860 (keeps the chart wide)
    const SUB = "₀₁₂₃₄₅₆₇₈₉";
    const fmtPrice = (p) => {
      if (p == null || !isFinite(p)) return "";
      if (Math.abs(p) < 0.001 && p !== 0) {
        const m = Math.abs(p).toFixed(12).match(/^0\.(0+)(\d{1,4})/);
        if (m) return (p < 0 ? "-" : "") + "0.0" + String(m[1].length).split("").map((d) => SUB[+d]).join("") + m[2];
      }
      return Number(p).toLocaleString("en-US", { minimumFractionDigits: dec(), maximumFractionDigits: dec() });
    };
    // show times in the viewer's own clock (the library's default is UTC)
    const tick = (t, type) => {
      const d = new Date(t * 1000);
      if (type === 0) return String(d.getFullYear());
      if (type === 1) return d.toLocaleDateString("en-GB", { month: "short" });
      if (type === 2) return String(d.getDate());
      return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    };
    const timeLabel = (t) => new Date(t * 1000).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
    function theme() {
      return {
        localization: { priceFormatter: fmtPrice, timeFormatter: timeLabel },
        layout: { background: { color: "transparent" }, textColor: css("--text-3"), fontFamily: "Space Grotesk, monospace", fontSize: 11 },
        grid: { vertLines: { color: "rgba(127,127,127,.06)" }, horzLines: { color: "rgba(127,127,127,.08)" } },
        rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false, timeVisible: tf !== "1d" && tf !== "1w", secondsVisible: false, tickMarkFormatter: tick },
        crosshair: { mode: 0 },
      };
    }
    function clear() { while (charts.length) { try { charts.pop().remove(); } catch (_) {} } }

    async function draw() {
      if (destroyed) return;
      $(".cp-hint").textContent = "يحمّل…";
      try { data = await opts.load(symbol, tf); } catch (e) { $(".cp-hint").textContent = "تعذّر تحميل البيانات الآن"; return; }
      if (destroyed) return;
      clear();
      const cs = data.candles || [];
      $(".cp-hint").textContent = cs.length ? "" : "لا توجد بيانات لهذا الإطار";
      const main = $(".cp-main"), osc = $(".cp-osc");
      main.innerHTML = ""; osc.innerHTML = "";
      const ch = LC.createChart(main, theme()); charts.push(ch);
      const candle = ch.addCandlestickSeries({ upColor: css("--up"), downColor: css("--down"), wickUpColor: css("--up"), wickDownColor: css("--down"), borderVisible: false,
        priceFormat: { type: "price", precision: dec(), minMove: Math.pow(10, -dec()) } });
      candle.setData(cs);
      const on = prefs.on, line = (color, w = 1.5, style = 0) => ch.addLineSeries({ color, lineWidth: w, lineStyle: style, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      const legend = [];
      if (on.vol && cs.some((c) => c.volume)) {
        const v = ch.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false });
        ch.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
        v.setData(cs.map((c) => ({ time: c.time, value: c.volume, color: c.close >= c.open ? "rgba(34,197,94,.28)" : "rgba(239,68,68,.28)" })));
      }
      if (on.ema) { [[20, "#C9A227"], [50, "#60A5FA"], [200, "#A78BFA"]].forEach(([n, col]) => line(col, n === 200 ? 2 : 1.5).setData(I.ema(cs, n))); legend.push("EMA 20/50/200"); }
      if (on.bb) { const b = I.bollinger(cs); line("rgba(148,163,184,.9)", 1, 2).setData(b.up); line("rgba(148,163,184,.6)", 1, 2).setData(b.mid); line("rgba(148,163,184,.9)", 1, 2).setData(b.lo); legend.push("بولينجر"); }
      if (on.vwap) { line("#F59E0B", 2).setData(I.vwap(cs)); legend.push("VWAP"); }
      if (on.st) { const s = I.supertrend(cs); line(css("--up"), 2).setData(s.up); line(css("--down"), 2).setData(s.down); legend.push("سوبر ترند"); }
      if (on.ichi) { const k = I.ichimoku(cs, TF_SEC[tf]); line("#38BDF8", 1).setData(k.tenkan); line("#F472B6", 1).setData(k.kijun);
        line("rgba(34,197,94,.55)", 1, 0).setData(k.spanA); line("rgba(239,68,68,.55)", 1, 0).setData(k.spanB); legend.push("إيشيموكو"); }
      // Aurivex signals: markers + levels of active ones
      if (on.sig && data.signals && data.signals.length) {
        // snap each signal to the candle that contains its time (works for every timeframe)
        const snap = (t) => { let lo = 0, hi = cs.length - 1, k = -1; while (lo <= hi) { const mid = (lo + hi) >> 1; if (cs[mid].time <= t) { k = mid; lo = mid + 1; } else hi = mid - 1; } return k < 0 ? null : cs[k].time; };
        const first = cs.length ? cs[0].time : 0;
        const markers = data.signals.map((s) => ({ t: Math.floor(new Date(s.bar_time).getTime() / 1000), s }))
          .filter((m) => m.t >= first).map((m) => ({ t: snap(m.t), s: m.s })).filter((m) => m.t != null).sort((a, b) => a.t - b.t)
          .map(({ t, s }) => ({ time: t, position: s.direction === 1 ? "belowBar" : "aboveBar", color: s.direction === 1 ? css("--up") : css("--down"),
            shape: s.direction === 1 ? "arrowUp" : "arrowDown", text: (s.direction === 1 ? "BUY " : "SELL ") + (s.grade || "") }));
        candle.setMarkers(markers);
        data.signals.filter((s) => s.status === "ACTIVE").slice(0, 2).forEach((s) => {
          const tp1 = s.tp1 != null ? s.tp1 : s.entry + 0.5 * (s.target - s.entry);
          [[s.entry, css("--brand"), "Entry", 0], [s.stop, css("--down"), "SL", 2], [tp1, css("--up"), "TP1", 2], [s.tp2 != null ? s.tp2 : s.target, css("--up"), "TP2", 0]]
            .forEach(([price, color, title, st]) => candle.createPriceLine({ price, color, lineWidth: 1, lineStyle: st, axisLabelVisible: true, title }));
        });
        legend.push("إشارات Aurivex");
      }
      // London (07-16 UTC) and New York (12-21 UTC) sessions as soft background bands (intraday only)
      if (on.sess && TF_SEC[tf] <= 3600) {
        const ss = ch.addHistogramSeries({ priceScaleId: "sess", priceLineVisible: false, lastValueVisible: false, base: 0 });
        ch.priceScale("sess").applyOptions({ scaleMargins: { top: 0, bottom: 0 }, visible: false });
        ss.setData(cs.map((c) => { const h = new Date(c.time * 1000).getUTCHours(), lon = h >= 7 && h < 16, ny = h >= 12 && h < 21;
          return { time: c.time, value: lon || ny ? 1 : 0, color: lon && ny ? "rgba(201,162,39,.10)" : lon ? "rgba(96,165,250,.07)" : ny ? "rgba(34,197,94,.07)" : "rgba(0,0,0,0)" }; }));
        legend.push("الجلسات: أزرق لندن، أخضر نيويورك، ذهبي التداخل");
      }
      // compare with another market (scaled to this chart's first visible price)
      if (cmpSym && cmpSym !== symbol) {
        try {
          const other = (await opts.load(cmpSym, tf)).candles || [];
          const byT = new Map(other.map((c) => [c.time, c.close]));
          const common = cs.filter((c) => byT.has(c.time));
          if (common.length > 5) {
            const k = common[0].close / byT.get(common[0].time);
            line("#E879F9", 1.5).setData(common.map((c) => ({ time: c.time, value: byT.get(c.time) * k })));
            const ch2 = (common[common.length - 1].close / common[0].close - 1) * 100, o2 = (byT.get(common[common.length - 1].time) / byT.get(common[0].time) - 1) * 100;
            legend.push(`مقارنة: ${esc(((opts.instruments || {})[cmpSym] || {}).name_ar || cmpSym)} (بنفسجي) ${o2 >= 0 ? "+" : ""}${o2.toFixed(1)}% مقابل ${ch2 >= 0 ? "+" : ""}${ch2.toFixed(1)}%`);
          }
        } catch (_) {}
      }
      // saved drawings
      const key = symbol + "|" + tf;
      (prefs.draw[symbol] || []).forEach((d) => {
        if (d.type === "h") candle.createPriceLine({ price: d.price, color: css("--text-2"), lineWidth: 1, lineStyle: 1, axisLabelVisible: true, title: "" });
        if (d.type === "t" && d.tf === tf) line(css("--text-2"), 1.5).setData([{ time: d.t1, value: d.p1 }, { time: d.t2, value: d.p2 }].sort((a, b) => a.time - b.time));
        if (d.type === "f") FIB.forEach((r) => candle.createPriceLine({ price: d.p1 + (d.p2 - d.p1) * r, color: r === 0.618 || r === 0.5 ? css("--brand") : "rgba(148,163,184,.8)",
          lineWidth: 1, lineStyle: r === 0 || r === 1 ? 0 : 2, axisLabelVisible: true, title: "فيبو " + (r * 100).toFixed(1) + "%" }));
      });
      void key;
      // oscillators
      const panes = OSCS.filter(([k]) => on[k]);
      panes.forEach(([k, label]) => {
        const div = document.createElement("div"); div.className = "cp-pane"; div.innerHTML = `<span class="cp-pane-t">${label}</span>`; osc.appendChild(div);
        const pc = LC.createChart(div, Object.assign(theme(), { timeScale: { visible: false, borderVisible: false }, localization: { priceFormatter: (p) => Number(p).toFixed(2) } })); charts.push(pc);
        const l = (color, w = 1.5) => pc.addLineSeries({ color, lineWidth: w, priceLineVisible: false, lastValueVisible: true });
        if (k === "rsi") { const s = l("#C9A227"); s.setData(I.rsi(cs)); [70, 30].forEach((p) => s.createPriceLine({ price: p, color: "rgba(148,163,184,.5)", lineWidth: 1, lineStyle: 2, axisLabelVisible: false })); }
        if (k === "macd") { const m = I.macd(cs); pc.addHistogramSeries({ priceLineVisible: false, lastValueVisible: false }).setData(m.hist.map((p) => ({ ...p, color: p.value >= 0 ? "rgba(34,197,94,.5)" : "rgba(239,68,68,.5)" }))); l("#60A5FA").setData(m.macd); l("#F59E0B").setData(m.signal); }
        if (k === "stoch") { const s = I.stoch(cs); const a = l("#60A5FA"); a.setData(s.k); l("#F59E0B").setData(s.d); [80, 20].forEach((p) => a.createPriceLine({ price: p, color: "rgba(148,163,184,.5)", lineWidth: 1, lineStyle: 2, axisLabelVisible: false })); }
        ch.timeScale().subscribeVisibleLogicalRangeChange((r) => { if (r) try { pc.timeScale().setVisibleLogicalRange(r); } catch (_) {} });
      });
      $(".cp-legend").textContent = legend.join(" · ");
      // drawing by click
      ch.subscribeClick((p) => {
        if (!mode || !p.point) return;
        const price = candle.coordinateToPrice(p.point.y), time = p.time;
        if (price == null) return;
        const list = (prefs.draw[symbol] = prefs.draw[symbol] || []);
        if (mode === "h") { list.push({ type: "h", price }); mode = null; finishDraw(); }
        else if (mode === "a") { mode = null; el.querySelectorAll("[data-draw]").forEach((b) => b.classList.remove("on"));
          if (opts.onAlert) opts.onAlert(symbol, price); $(".cp-hint").textContent = ""; }
        else if (mode === "f") {
          if (!pendingTrend) { pendingTrend = { t1: time, p1: price }; $(".cp-hint").textContent = "اضغط نهاية الحركة (القمة أو القاع)"; return; }
          list.push({ type: "f", p1: pendingTrend.p1, p2: price }); pendingTrend = null; mode = null; finishDraw();
        }
        else if (mode === "t" && time) {
          if (!pendingTrend) { pendingTrend = { t1: time, p1: price }; $(".cp-hint").textContent = "اضغط نقطة النهاية للخط"; return; }
          list.push({ type: "t", tf, ...pendingTrend, t2: time, p2: price }); pendingTrend = null; mode = null; finishDraw();
        }
      });
      // live last price
      const last = cs[cs.length - 1];
      setHead(last ? last.close : null, cs.length > 1 ? cs[cs.length - 2].close : null);
      const ro = new ResizeObserver(() => charts.forEach((c, i) => { try { const box = i === 0 ? main : osc.children[i - 1]; if (box) c.applyOptions({ width: box.clientWidth, height: box.clientHeight }); } catch (_) {} }));
      ro.observe(main);
      ch.timeScale().fitContent();
      if (cs.length > 160) ch.timeScale().setVisibleLogicalRange({ from: cs.length - 160, to: cs.length + 4 });
      startLive(candle, cs);
    }
    function setHead(px, prev) {
      $(".cp-px").textContent = px == null ? "—" : Number(px).toLocaleString("en-US", { minimumFractionDigits: dec(), maximumFractionDigits: dec() });
      if (px != null && prev) { const ch = (px / prev - 1) * 100; const c = $(".cp-chg"); c.textContent = (ch >= 0 ? "▲ " : "▼ ") + Math.abs(ch).toFixed(2) + "%"; c.className = "cp-chg num " + (ch >= 0 ? "up" : "down"); }
    }
    function startLive(candle, cs) {
      clearInterval(live);
      if (!opts.quote || !cs.length) return;
      live = setInterval(async () => {
        if (destroyed || !el.isConnected) return clearInterval(live);
        const px = await opts.quote(symbol).catch(() => null);
        if (px == null) return;
        const last = cs[cs.length - 1], now = Math.floor(Date.now() / 1000), step = TF_SEC[tf];
        if (now >= last.time + step && tf !== "1w") { const b = { time: last.time + step * Math.floor((now - last.time) / step), open: last.close, high: px, low: px, close: px, volume: 0 }; cs.push(b); candle.update(b); }
        else { last.close = px; last.high = Math.max(last.high, px); last.low = Math.min(last.low, px); candle.update(last); }
        setHead(px, cs.length > 1 ? cs[cs.length - 2].close : null);
      }, 5000);
    }
    function finishDraw() { save(prefs); el.querySelectorAll("[data-draw]").forEach((b) => b.classList.remove("on")); draw(); }

    el.querySelectorAll("[data-tf]").forEach((b) => b.onclick = () => { tf = b.dataset.tf; prefs.tf = tf; save(prefs); el.querySelectorAll("[data-tf]").forEach((x) => x.classList.toggle("on", x === b)); draw(); });
    el.querySelectorAll("[data-draw]").forEach((b) => b.onclick = () => {
      const d = b.dataset.draw;
      if (d === "x") { prefs.draw[symbol] = []; save(prefs); draw(); return; }
      mode = mode === d ? null : d; pendingTrend = null;
      el.querySelectorAll("[data-draw]").forEach((x) => x.classList.toggle("on", x.dataset.draw === mode));
      $(".cp-hint").textContent = mode === "h" ? "اضغط على الشارت عند السعر المطلوب" : mode === "t" ? "اضغط نقطة البداية ثم النهاية"
        : mode === "f" ? "اضغط بداية الحركة ثم نهايتها" : mode === "a" ? "اضغط على السعر الذي تريد التنبيه عنده" : "";
    });
    $("[data-ind]").onclick = () => $(".cp-ind").classList.toggle("hidden");
    $(".cp-cmp").onchange = (e) => { cmpSym = e.target.value; draw(); };
    el.querySelectorAll(".cp-ind input").forEach((c) => c.onchange = () => { prefs.on[c.dataset.k] = c.checked; save(prefs); draw(); });
    draw();
    return { setSymbol(s) { symbol = s; draw(); }, destroy() { destroyed = true; clearInterval(live); clear(); }, redraw: draw };
  }
  root.ChartPro = { mount, TFS, TF_SEC };
})(typeof window !== "undefined" ? window : globalThis);
