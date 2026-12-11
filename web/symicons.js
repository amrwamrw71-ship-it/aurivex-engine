/* Aurivex market icons: a small picture for every market (gold bars, silver bars, oil, currency flags,
   coin logos, index chips). Pure SVG, no downloads. window.AurivexSymIcon(symbol, assetClass) -> svg string */
(function (root) {
  "use strict";
  const coin = (bg, fg, glyph, size = 13) => `<circle cx="14" cy="14" r="12.5" fill="${bg}"/><circle cx="14" cy="14" r="12.5" fill="url(#shine)" opacity=".35"/>
    <text x="14" y="14.5" text-anchor="middle" dominant-baseline="central" font-family="Space Grotesk, Arial, sans-serif" font-weight="700" font-size="${size}" fill="${fg}">${glyph}</text>`;
  const bars = (a, b, c) => `<path d="M5 21h8l-1.6-5H6.6z" fill="url(#${a})"/><path d="M15 21h8l-1.6-5h-4.8z" fill="url(#${a})"/><path d="M10 15h8l-1.6-5h-4.8z" fill="url(#${a})"/>
    <path d="M6.6 16h4.8M16.6 16h4.8M11.6 10h4.8" stroke="${b}" stroke-width=".8"/><path d="M4 22.2h20" stroke="${c}" stroke-width="1.2" stroke-linecap="round" opacity=".5"/>`;
  const FLAG = {
    USD: `<rect width="28" height="28" fill="#B22234"/><path d="M0 4h28M0 9.5h28M0 15h28M0 20.5h28M0 26h28" stroke="#fff" stroke-width="2.6"/><rect width="13" height="13" fill="#3C3B6E"/><circle cx="4" cy="4" r=".9" fill="#fff"/><circle cx="9" cy="4" r=".9" fill="#fff"/><circle cx="6.5" cy="8" r=".9" fill="#fff"/>`,
    EUR: `<rect width="28" height="28" fill="#003399"/>${[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((k) => `<circle cx="${14 + 7 * Math.cos(k * Math.PI / 6)}" cy="${14 + 7 * Math.sin(k * Math.PI / 6)}" r="1.1" fill="#FFCC00"/>`).join("")}`,
    GBP: `<rect width="28" height="28" fill="#012169"/><path d="M0 0l28 28M28 0L0 28" stroke="#fff" stroke-width="5"/><path d="M0 0l28 28M28 0L0 28" stroke="#C8102E" stroke-width="2"/><path d="M14 0v28M0 14h28" stroke="#fff" stroke-width="7"/><path d="M14 0v28M0 14h28" stroke="#C8102E" stroke-width="4"/>`,
    JPY: `<rect width="28" height="28" fill="#fff"/><circle cx="14" cy="14" r="6.5" fill="#BC002D"/>`,
    CHF: `<rect width="28" height="28" fill="#D52B1E"/><path d="M14 7v14M7 14h14" stroke="#fff" stroke-width="4.5"/>`,
    CAD: `<rect width="28" height="28" fill="#fff"/><rect width="7" height="28" fill="#D80621"/><rect x="21" width="7" height="28" fill="#D80621"/><path d="M14 8l1.4 3 2.2-1-.8 4.2 2-1.2-.6 2.6-3.2 1v2.4h-2v-2.4l-3.2-1-.6-2.6 2 1.2-.8-4.2 2.2 1z" fill="#D80621"/>`,
    AUD: `<rect width="28" height="28" fill="#00008B"/><path d="M0 0l12 12M12 0L0 12" stroke="#fff" stroke-width="2"/><path d="M6 0v12M0 6h12" stroke="#fff" stroke-width="3"/><path d="M6 0v12M0 6h12" stroke="#E4002B" stroke-width="1.6"/><circle cx="20" cy="19" r="1.6" fill="#fff"/><circle cx="22" cy="10" r="1.1" fill="#fff"/><circle cx="7" cy="21" r="2" fill="#fff"/>`,
    NZD: `<rect width="28" height="28" fill="#00247D"/><path d="M0 0l12 12M12 0L0 12" stroke="#fff" stroke-width="2"/><path d="M6 0v12M0 6h12" stroke="#fff" stroke-width="3"/><path d="M6 0v12M0 6h12" stroke="#CC142B" stroke-width="1.6"/><circle cx="20" cy="18" r="1.4" fill="#CC142B" stroke="#fff" stroke-width=".6"/><circle cx="22.5" cy="11" r="1.2" fill="#CC142B" stroke="#fff" stroke-width=".6"/>`,
  };
  const pair = (a, b) => `<defs><clipPath id="ca"><circle cx="10" cy="11" r="8.5"/></clipPath><clipPath id="cb"><circle cx="18" cy="17" r="8.5"/></clipPath></defs>
    <g clip-path="url(#ca)"><g transform="translate(1.5 2.5) scale(.6)">${FLAG[a] || `<rect width="28" height="28" fill="#555"/>`}</g></g>
    <g clip-path="url(#cb)"><g transform="translate(9.5 8.5) scale(.6)">${FLAG[b] || `<rect width="28" height="28" fill="#555"/>`}</g></g>
    <circle cx="18" cy="17" r="8.5" fill="none" stroke="rgba(0,0,0,.35)" stroke-width=".8"/>`;
  const chip = (bg, fg, txt) => `<rect x="2" y="5" width="24" height="18" rx="5" fill="${bg}"/><path d="M5 18l4-4 3 2 5-6 4 3" fill="none" stroke="${fg}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" opacity=".55"/>
    <text x="14" y="15" text-anchor="middle" dominant-baseline="central" font-family="Space Grotesk, Arial, sans-serif" font-weight="700" font-size="7.5" fill="${fg}">${txt}</text>`;
  const SPECIAL = {
    XAUUSD: bars("gold", "#FFF3B0", "#C9A227"), XAGUSD: bars("silver", "#FFFFFF", "#9AA3AD"),
    WTI: `<path d="M14 4c4.5 6 7 9.5 7 13a7 7 0 0 1-14 0c0-3.5 2.5-7 7-13z" fill="url(#oil)"/><path d="M11 17a3 3 0 0 0 3 3" stroke="#F59E0B" stroke-width="1.4" fill="none" stroke-linecap="round"/>`,
    BTCUSD: coin("#F7931A", "#fff", "₿", 15), ETHUSD: `<circle cx="14" cy="14" r="12.5" fill="#627EEA"/><path d="M14 5l5.5 9.2L14 17.5l-5.5-3.3z" fill="#fff" opacity=".95"/><path d="M14 18.6l5.5-3.2L14 23l-5.5-7.6z" fill="#fff" opacity=".7"/>`,
    SOLUSD: `<circle cx="14" cy="14" r="12.5" fill="#111"/><path d="M8.5 9.5h10l1.5-1.5h-10zM8.5 14.8h10l1.5-1.5h-10zM8 18.5h10l1.5 1.5h-10z" fill="url(#sol)"/>`,
    BNBUSD: coin("#F3BA2F", "#1E2026", "◆", 12), XRPUSD: coin("#23292F", "#fff", "✕", 12), ADAUSD: coin("#0033AD", "#fff", "₳", 14),
    LINKUSD: `<circle cx="14" cy="14" r="12.5" fill="#2A5ADA"/><path d="M14 7l6 3.5v7L14 21l-6-3.5v-7z" fill="none" stroke="#fff" stroke-width="2.2"/>`,
    AVAXUSD: `<circle cx="14" cy="14" r="12.5" fill="#E84142"/><path d="M14 7.5l6.5 12h-4l-2.5-4.6-2.5 4.6h-4z" fill="#fff"/>`,
    DOGEUSD: coin("#C2A633", "#fff", "Ð", 14), SHIBUSD: coin("#FFA409", "#7A2E00", "SHIB", 7), PEPEUSD: `<circle cx="14" cy="14" r="12.5" fill="#3D9B3B"/><ellipse cx="10" cy="11" rx="3.4" ry="2.6" fill="#fff"/><ellipse cx="18" cy="11" rx="3.4" ry="2.6" fill="#fff"/><circle cx="10.8" cy="11.3" r="1.2" fill="#111"/><circle cx="18.8" cy="11.3" r="1.2" fill="#111"/><path d="M8 18c3.5 2.5 8.5 2.5 12 0" stroke="#7A2D2D" stroke-width="1.6" fill="none" stroke-linecap="round"/>`,
    WIFUSD: coin("#D9A26A", "#3B2312", "WIF", 8), BONKUSD: coin("#F8A900", "#7A1C00", "BONK", 6.5), FLOKIUSD: coin("#F2A33A", "#3B1F00", "FLOKI", 6),
    NAS100: chip("#1E3A8A", "#BFDBFE", "NDX"), US500: chip("#14532D", "#BBF7D0", "SPX"), US30: chip("#7C2D12", "#FED7AA", "DJI"), GER40: chip("#111", "#FDE047", "DAX"),
    AAPL: chip("#3F3F46", "#F4F4F5", "AAPL"), NVDA: chip("#365314", "#D9F99D", "NVDA"), SPY: chip("#1E3A8A", "#E0E7FF", "SPY"),
  };
  const DEFS = `<defs><linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFE38A"/><stop offset=".55" stop-color="#E0B33A"/><stop offset="1" stop-color="#A97C12"/></linearGradient>
    <linearGradient id="silver" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".55" stop-color="#C9CFD6"/><stop offset="1" stop-color="#8A939C"/></linearGradient>
    <linearGradient id="oil" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3A3A3A"/><stop offset="1" stop-color="#0A0A0A"/></linearGradient>
    <linearGradient id="sol" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#9945FF"/><stop offset="1" stop-color="#14F195"/></linearGradient>
    <radialGradient id="shine" cx=".3" cy=".25" r=".8"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>`;
  function icon(sym, cls) {
    let body = SPECIAL[sym];
    if (!body && cls === "forex" && sym.length === 6) body = pair(sym.slice(0, 3), sym.slice(3, 6));
    if (!body) {
      const base = sym.replace(/USD$/, "");
      const hue = [...base].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
      body = coin(`hsl(${hue} 65% 45%)`, "#fff", base.slice(0, 4), base.length > 3 ? 7 : 9);
    }
    return `<svg viewBox="0 0 28 28" width="100%" height="100%" aria-hidden="true">${DEFS}${body}</svg>`;
  }
  root.AurivexSymIcon = icon;
})(typeof window !== "undefined" ? window : globalThis);
