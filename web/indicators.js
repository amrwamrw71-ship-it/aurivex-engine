/* Aurivex indicators (shared by the desktop app and the phone app).
   Every function takes candles [{time, open, high, low, close, volume}] and returns
   [{time, value}] series (null values are skipped), computed only from past bars. */
(function (root) {
  "use strict";
  const pts = (cs, vals) => cs.map((c, i) => ({ time: c.time, value: vals[i] })).filter((p) => p.value != null && isFinite(p.value));
  function emaArr(vals, n) {
    const k = 2 / (n + 1), out = new Array(vals.length).fill(null);
    let prev = null, seed = 0, cnt = 0;
    for (let i = 0; i < vals.length; i++) {
      const v = vals[i];
      if (v == null) continue;
      if (prev == null) { seed += v; cnt++; if (cnt === n) { prev = seed / n; out[i] = prev; } continue; }
      prev = v * k + prev * (1 - k); out[i] = prev;
    }
    return out;
  }
  function smaArr(vals, n) {
    const out = new Array(vals.length).fill(null); let s = 0;
    for (let i = 0; i < vals.length; i++) { s += vals[i]; if (i >= n) s -= vals[i - n]; if (i >= n - 1) out[i] = s / n; }
    return out;
  }
  function stdArr(vals, n) {
    const out = new Array(vals.length).fill(null);
    for (let i = n - 1; i < vals.length; i++) {
      let m = 0; for (let j = i - n + 1; j <= i; j++) m += vals[j]; m /= n;
      let v = 0; for (let j = i - n + 1; j <= i; j++) v += (vals[j] - m) ** 2; out[i] = Math.sqrt(v / n);
    }
    return out;
  }
  function trArr(cs) { return cs.map((c, i) => i === 0 ? c.high - c.low : Math.max(c.high - c.low, Math.abs(c.high - cs[i - 1].close), Math.abs(c.low - cs[i - 1].close))); }
  function rmaArr(vals, n) { // Wilder smoothing
    const out = new Array(vals.length).fill(null); let prev = null, s = 0;
    for (let i = 0; i < vals.length; i++) {
      if (prev == null) { s += vals[i]; if (i === n - 1) { prev = s / n; out[i] = prev; } continue; }
      prev = (prev * (n - 1) + vals[i]) / n; out[i] = prev;
    }
    return out;
  }
  const closes = (cs) => cs.map((c) => c.close);

  const I = {
    ema: (cs, n) => pts(cs, emaArr(closes(cs), n)),
    sma: (cs, n) => pts(cs, smaArr(closes(cs), n)),
    bollinger(cs, n = 20, k = 2) {
      const c = closes(cs), m = smaArr(c, n), sd = stdArr(c, n);
      return { mid: pts(cs, m), up: pts(cs, m.map((v, i) => v == null ? null : v + k * sd[i])), lo: pts(cs, m.map((v, i) => v == null ? null : v - k * sd[i])) };
    },
    vwap(cs, n = 50) {
      const tp = cs.map((c) => (c.high + c.low + c.close) / 3), vol = cs.map((c) => c.volume || 0);
      const hasVol = vol.slice(-300).some((v) => v > 0), out = new Array(cs.length).fill(null);
      let pv = 0, vv = 0, ts = 0;
      for (let i = 0; i < cs.length; i++) {
        pv += tp[i] * (hasVol ? vol[i] : 1); vv += hasVol ? vol[i] : 1; ts += tp[i];
        if (i >= n) { pv -= tp[i - n] * (hasVol ? vol[i - n] : 1); vv -= hasVol ? vol[i - n] : 1; }
        if (i >= n - 1) out[i] = vv > 0 ? pv / vv : null;
      }
      return pts(cs, out);
    },
    atr: (cs, n = 14) => pts(cs, rmaArr(trArr(cs), n)),
    rsi(cs, n = 14) {
      const c = closes(cs), up = [0], dn = [0];
      for (let i = 1; i < c.length; i++) { const d = c[i] - c[i - 1]; up.push(Math.max(d, 0)); dn.push(Math.max(-d, 0)); }
      const au = rmaArr(up, n), ad = rmaArr(dn, n);
      return pts(cs, au.map((u, i) => u == null || ad[i] == null ? null : ad[i] === 0 ? 100 : 100 - 100 / (1 + u / ad[i])));
    },
    macd(cs, f = 12, s = 26, sig = 9) {
      const c = closes(cs), ef = emaArr(c, f), es = emaArr(c, s);
      const line = ef.map((v, i) => v == null || es[i] == null ? null : v - es[i]);
      const first = line.findIndex((v) => v != null);
      const sl = new Array(line.length).fill(null);
      if (first >= 0) { const e = emaArr(line.slice(first), sig); e.forEach((v, j) => { sl[first + j] = v; }); }
      return { macd: pts(cs, line), signal: pts(cs, sl), hist: pts(cs, line.map((v, i) => v == null || sl[i] == null ? null : v - sl[i])) };
    },
    stoch(cs, n = 14, k = 3, d = 3) {
      const raw = cs.map((c, i) => {
        if (i < n - 1) return null;
        let hh = -Infinity, ll = Infinity;
        for (let j = i - n + 1; j <= i; j++) { hh = Math.max(hh, cs[j].high); ll = Math.min(ll, cs[j].low); }
        return hh === ll ? 50 : ((c.close - ll) / (hh - ll)) * 100;
      });
      const first = raw.findIndex((v) => v != null), kk = new Array(raw.length).fill(null), dd = new Array(raw.length).fill(null);
      if (first >= 0) {
        const ks = smaArr(raw.slice(first), k); ks.forEach((v, j) => { kk[first + j] = v; });
        const f2 = kk.findIndex((v) => v != null);
        if (f2 >= 0) smaArr(kk.slice(f2), d).forEach((v, j) => { dd[f2 + j] = v; });
      }
      return { k: pts(cs, kk), d: pts(cs, dd) };
    },
    supertrend(cs, n = 10, mult = 3) {
      const a = rmaArr(trArr(cs), n), up = [], dn = [], line = [], dir = [];
      for (let i = 0; i < cs.length; i++) {
        const hl2 = (cs[i].high + cs[i].low) / 2;
        if (a[i] == null) { up.push(null); dn.push(null); line.push(null); dir.push(0); continue; }
        let u = hl2 + mult * a[i], l = hl2 - mult * a[i];
        const pu = up[i - 1], pl = dn[i - 1], pc = cs[i - 1] ? cs[i - 1].close : null;
        if (pu != null && !(u < pu || pc > pu)) u = pu;
        if (pl != null && !(l > pl || pc < pl)) l = pl;
        let d = dir[i - 1] || 1;
        if (d === 1 && cs[i].close < l) d = -1; else if (d === -1 && cs[i].close > u) d = 1;
        up.push(u); dn.push(l); dir.push(d); line.push(d === 1 ? l : u);
      }
      return { up: pts(cs, line.map((v, i) => dir[i] === 1 ? v : null)), down: pts(cs, line.map((v, i) => dir[i] === -1 ? v : null)) };
    },
    ichimoku(cs, step) {
      const hh = (i, n) => { let h = -Infinity; for (let j = Math.max(0, i - n + 1); j <= i; j++) h = Math.max(h, cs[j].high); return h; };
      const ll = (i, n) => { let l = Infinity; for (let j = Math.max(0, i - n + 1); j <= i; j++) l = Math.min(l, cs[j].low); return l; };
      const tenkan = cs.map((c, i) => i >= 8 ? (hh(i, 9) + ll(i, 9)) / 2 : null);
      const kijun = cs.map((c, i) => i >= 25 ? (hh(i, 26) + ll(i, 26)) / 2 : null);
      const spanA = [], spanB = [];
      const last = cs[cs.length - 1] ? cs[cs.length - 1].time : 0;
      for (let i = 0; i < cs.length + 26; i++) {
        const src = i - 26;
        const t = i < cs.length ? cs[i].time : last + (i - cs.length + 1) * step;
        if (src < 0) continue;
        const a = tenkan[src] != null && kijun[src] != null ? (tenkan[src] + kijun[src]) / 2 : null;
        const b = src >= 51 ? (hh(src, 52) + ll(src, 52)) / 2 : null;
        if (a != null) spanA.push({ time: t, value: a });
        if (b != null) spanB.push({ time: t, value: b });
      }
      return { tenkan: pts(cs, tenkan), kijun: pts(cs, kijun), spanA, spanB };
    },
  };
  root.AurivexIndicators = I;
})(typeof window !== "undefined" ? window : globalThis);
