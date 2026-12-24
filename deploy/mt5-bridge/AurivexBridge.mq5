//+------------------------------------------------------------------+
//| Aurivex bridge EA: talks to Aurivex through plain files in the   |
//| folder Common\Files\aurivex\<login>\ (one folder per account, so |
//| several terminals can run on one machine). No Python IPC, no DLL,|
//| no #include, so it compiles on a fresh terminal.                 |
//| status: aurivex_status.txt every second (account + positions).   |
//| commands: aurivex_cmd.txt, one per line, "rid;CMD;args":         |
//|   PING                       -> alive check, never trades        |
//|   SPEC;symbol                -> contract/tick/volume + bid/ask   |
//|   SYMBOLS;text               -> symbol names containing text     |
//|   CATALOG;offset             -> 40 symbols from offset with      |
//|        name|group|tradable|open_now|tick_age_s|spread_points     |
//|   BUY|SELL;symbol;volume;sl;tp;comment                            |
//|   CLOSE;ticket   MODIFY;ticket;sl;tp   PARTIAL;ticket;volume      |
//|   DEAL;positionTicket        -> exit price of a closed position  |
//|   BARS;symbol;5|60;count     -> candles into aurivex_bars.txt    |
//| replies appended to aurivex_out.txt as "rid;CMD;key=value;..."   |
//+------------------------------------------------------------------+
#define MAGIC 20261212

uint   g_retcode = 0;

// every account has its own folder: Common\Files\aurivex\<login>\ (several terminals can run side by side)
string F(string name) { return "aurivex\\" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "\\" + name; }
ulong  g_order = 0;
double g_price = 0;

ENUM_ORDER_TYPE_FILLING Filling(string sym)
{
   long m = SymbolInfoInteger(sym, SYMBOL_FILLING_MODE);
   if((m & SYMBOL_FILLING_FOK) == SYMBOL_FILLING_FOK) return ORDER_FILLING_FOK;
   if((m & SYMBOL_FILLING_IOC) == SYMBOL_FILLING_IOC) return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
}

bool Send(MqlTradeRequest &rq)
{
   MqlTradeResult rs; ZeroMemory(rs);
   bool ok = OrderSend(rq, rs);
   g_retcode = rs.retcode; g_order = (rs.order != 0 ? rs.order : rs.deal); g_price = rs.price;
   return ok && (rs.retcode == TRADE_RETCODE_DONE || rs.retcode == TRADE_RETCODE_PLACED || rs.retcode == TRADE_RETCODE_DONE_PARTIAL);
}

bool Market(bool buy, string sym, double vol, double sl, double tp, string cmt, ulong position = 0)
{
   MqlTradeRequest rq; ZeroMemory(rq);
   rq.action = TRADE_ACTION_DEAL; rq.symbol = sym; rq.volume = vol; rq.deviation = 50; rq.comment = cmt; rq.magic = MAGIC;
   rq.type = buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   rq.price = buy ? SymbolInfoDouble(sym, SYMBOL_ASK) : SymbolInfoDouble(sym, SYMBOL_BID);
   rq.sl = sl; rq.tp = tp; rq.position = position; rq.type_filling = Filling(sym);
   return Send(rq);
}

bool ClosePos(ulong ticket, double vol)
{
   if(!PositionSelectByTicket(ticket)) { g_retcode = 0; return false; }
   string sym = PositionGetString(POSITION_SYMBOL);
   bool isBuy = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY);
   if(vol <= 0) vol = PositionGetDouble(POSITION_VOLUME);
   return Market(!isBuy, sym, vol, 0, 0, "aurivex close", ticket);
}

bool ModifyPos(ulong ticket, double sl, double tp)
{
   if(!PositionSelectByTicket(ticket)) { g_retcode = 0; return false; }
   MqlTradeRequest rq; ZeroMemory(rq);
   rq.action = TRADE_ACTION_SLTP; rq.position = ticket; rq.symbol = PositionGetString(POSITION_SYMBOL); rq.sl = sl; rq.tp = tp; rq.magic = MAGIC;
   return Send(rq);
}

void WriteStatus()
{
   int h = FileOpen(F("aurivex_status.tmp"), FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   FileWriteString(h, StringFormat("login=%I64d;server=%s;connected=%d;trade_allowed=%d;balance=%.2f;equity=%.2f;margin_free=%.2f;currency=%s;leverage=%I64d;positions=%d;time=%s;local=%I64d;credit=%.2f;hedging=%d\n",
      AccountInfoInteger(ACCOUNT_LOGIN), AccountInfoString(ACCOUNT_SERVER), (int)TerminalInfoInteger(TERMINAL_CONNECTED),
      (int)(TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED)), AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY),
      AccountInfoDouble(ACCOUNT_MARGIN_FREE), AccountInfoString(ACCOUNT_CURRENCY), AccountInfoInteger(ACCOUNT_LEVERAGE),
      PositionsTotal(), TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), (long)TimeLocal(), AccountInfoDouble(ACCOUNT_CREDIT),
      (int)(AccountInfoInteger(ACCOUNT_MARGIN_MODE) == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)));
   for(int i = 0; i < PositionsTotal(); i++)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      FileWriteString(h, StringFormat("pos=%I64u;symbol=%s;type=%d;volume=%.2f;open=%.8f;sl=%.8f;tp=%.8f;price=%.8f;profit=%.2f;magic=%I64d;comment=%s\n",
         t, PositionGetString(POSITION_SYMBOL), (int)PositionGetInteger(POSITION_TYPE), PositionGetDouble(POSITION_VOLUME),
         PositionGetDouble(POSITION_PRICE_OPEN), PositionGetDouble(POSITION_SL), PositionGetDouble(POSITION_TP),
         PositionGetDouble(POSITION_PRICE_CURRENT), PositionGetDouble(POSITION_PROFIT), PositionGetInteger(POSITION_MAGIC),
         PositionGetString(POSITION_COMMENT)));
   }
   FileClose(h);
   FileMove(F("aurivex_status.tmp"), FILE_COMMON, F("aurivex_status.txt"), FILE_COMMON | FILE_REWRITE);
}

void Reply(string line)
{
   int h = FileOpen(F("aurivex_out.txt"), FILE_READ | FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   FileSeek(h, 0, SEEK_END);
   FileWriteString(h, line + "\n");
   FileClose(h);
}

string Spec(string sym)
{
   if(!SymbolSelect(sym, true)) return "ok=0;msg=unknown symbol";
   return StringFormat("ok=1;contract=%.8f;tick_size=%.10f;tick_value=%.10f;step=%.4f;vmin=%.4f;vmax=%.4f;bid=%.8f;ask=%.8f;digits=%d;stops_level=%d",
      SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE), SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE),
      SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE), SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP),
      SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN), SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX),
      SymbolInfoDouble(sym, SYMBOL_BID), SymbolInfoDouble(sym, SYMBOL_ASK),
      (int)SymbolInfoInteger(sym, SYMBOL_DIGITS), (int)SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL));
}

string Symbols(string text)
{
   string out = "ok=1;names=";
   int n = SymbolsTotal(false), found = 0;
   for(int i = 0; i < n && found < 40; i++)
   {
      string s = SymbolName(i, false);
      if(StringFind(s, text) >= 0) { out += (found > 0 ? "," : "") + s; found++; }
   }
   return out;
}

bool InSession(string sym)
{
   MqlDateTime t; datetime now = TimeTradeServer(); TimeToStruct(now, t);
   datetime from, to; uint secs = t.hour * 3600 + t.min * 60 + t.sec;
   for(uint i = 0; i < 10; i++)
   {
      if(!SymbolInfoSessionTrade(sym, (ENUM_DAY_OF_WEEK)t.day_of_week, i, from, to)) break;
      uint f = (uint)(from % 86400), e = (uint)(to % 86400);
      if(to - from >= 86400) return true;
      if(f <= e ? (secs >= f && secs < e) : (secs >= f || secs < e)) return true;
   }
   return false;
}

string Catalog(int offset)
{
   int n = SymbolsTotal(false);
   string out = StringFormat("ok=1;total=%d;items=", n);
   for(int i = offset; i < n && i < offset + 40; i++)
   {
      string s = SymbolName(i, false);
      string g = SymbolInfoString(s, SYMBOL_PATH);
      int cut = StringFind(g, "\\");
      if(cut > 0) g = StringSubstr(g, 0, cut);
      StringReplace(g, ",", " "); StringReplace(g, ";", " "); StringReplace(g, "|", " ");
      long mode = SymbolInfoInteger(s, SYMBOL_TRADE_MODE);
      long age = (long)(TimeTradeServer() - (datetime)SymbolInfoInteger(s, SYMBOL_TIME));
      out += (i > offset ? "," : "") + StringFormat("%s|%s|%d|%d|%I64d|%d", s, g, mode == SYMBOL_TRADE_MODE_FULL ? 1 : 0,
             InSession(s) ? 1 : 0, age, (int)SymbolInfoInteger(s, SYMBOL_SPREAD));
   }
   return out;
}

// the broker's own candles, oldest first, into aurivex_bars.txt; the last one is still forming (Python drops it by the clock)
string Bars(string sym, int minutes, int count)
{
   if(!SymbolSelect(sym, true)) return "ok=0;msg=unknown symbol";
   ENUM_TIMEFRAMES tf = minutes == 5 ? PERIOD_M5 : minutes == 60 ? PERIOD_H1 : PERIOD_CURRENT;
   if(tf == PERIOD_CURRENT) return "ok=0;msg=bad timeframe";
   MqlRates r[];
   int n = CopyRates(sym, tf, 0, MathMin(count, 5000), r);      // the first call may only start the download
   if(n <= 0) return StringFormat("ok=0;msg=no candles yet %d", GetLastError());
   int h = FileOpen(F("aurivex_bars.tmp"), FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return "ok=0;msg=no file";
   for(int i = 0; i < n; i++)
      FileWriteString(h, StringFormat("%I64d,%.8f,%.8f,%.8f,%.8f\n", (long)r[i].time, r[i].open, r[i].high, r[i].low, r[i].close));
   FileClose(h);
   if(!FileMove(F("aurivex_bars.tmp"), FILE_COMMON, F("aurivex_bars.txt"), FILE_COMMON | FILE_REWRITE)) return "ok=0;msg=not moved";
   return StringFormat("ok=1;count=%d;server=%I64d;gmt=%I64d", n, (long)TimeTradeServer(), (long)TimeGMT());
}

string DealExit(ulong position)
{
   if(!HistorySelectByPosition(position)) return "ok=0;msg=no history";
   double price = 0; double profit = 0; double left = 0; int outs = 0;
   for(int i = 0; i < HistoryDealsTotal(); i++)
   {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      profit += HistoryDealGetDouble(d, DEAL_PROFIT) + HistoryDealGetDouble(d, DEAL_SWAP) + HistoryDealGetDouble(d, DEAL_COMMISSION);
      long e = HistoryDealGetInteger(d, DEAL_ENTRY);
      double vol = HistoryDealGetDouble(d, DEAL_VOLUME);
      if(e == DEAL_ENTRY_IN) left += vol;
      if(e == DEAL_ENTRY_OUT || e == DEAL_ENTRY_OUT_BY) { price = HistoryDealGetDouble(d, DEAL_PRICE); outs++; left -= vol; }
   }
   return StringFormat("ok=%d;price=%.8f;profit=%.2f", outs > 0 && left < 0.000001 ? 1 : 0, price, profit);      // half closed at TP1 is not closed
}

void RunCommands()
{
   if(!FileIsExist(F("aurivex_cmd.txt"), FILE_COMMON)) return;
   int h = FileOpen(F("aurivex_cmd.txt"), FILE_READ | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   string lines[]; int n = 0;
   while(!FileIsEnding(h)) { string l = FileReadString(h); if(StringLen(l) > 0) { ArrayResize(lines, n + 1); lines[n++] = l; } }
   FileClose(h);
   FileDelete(F("aurivex_cmd.txt"), FILE_COMMON);
   for(int i = 0; i < n; i++)
   {
      string p[]; int k = StringSplit(lines[i], ';', p);
      if(k < 2) continue;
      string rid = p[0], cmd = p[1], res = "ok=0;msg=bad command";
      bool ok = false;
      if(cmd == "PING") res = StringFormat("ok=1;connected=%d;trade_allowed=%d", (int)TerminalInfoInteger(TERMINAL_CONNECTED),
                                             (int)(TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED)));
      else if(cmd == "SPEC" && k >= 3) res = Spec(p[2]);
      else if(cmd == "SYMBOLS" && k >= 3) res = Symbols(p[2]);
      else if(cmd == "CATALOG" && k >= 3) res = Catalog((int)StringToInteger(p[2]));
      else if(cmd == "BARS" && k >= 5) res = Bars(p[2], (int)StringToInteger(p[3]), (int)StringToInteger(p[4]));
      else if(cmd == "DEAL" && k >= 3) res = DealExit((ulong)StringToInteger(p[2]));
      else if((cmd == "BUY" || cmd == "SELL") && k >= 7)
      {
         string sym = p[2];
         SymbolSelect(sym, true);
         ok = Market(cmd == "BUY", sym, StringToDouble(p[3]), StringToDouble(p[4]), StringToDouble(p[5]), p[6]);
         res = StringFormat("ok=%d;retcode=%u;ticket=%I64u;price=%.8f", (int)ok, g_retcode, g_order, g_price);
      }
      else if(cmd == "CLOSE" && k >= 3)
      { ok = ClosePos((ulong)StringToInteger(p[2]), 0); res = StringFormat("ok=%d;retcode=%u;price=%.8f", (int)ok, g_retcode, g_price); }
      else if(cmd == "MODIFY" && k >= 5)
      { ok = ModifyPos((ulong)StringToInteger(p[2]), StringToDouble(p[3]), StringToDouble(p[4])); res = StringFormat("ok=%d;retcode=%u", (int)ok, g_retcode); }
      else if(cmd == "PARTIAL" && k >= 4)
      { ok = ClosePos((ulong)StringToInteger(p[2]), StringToDouble(p[3])); res = StringFormat("ok=%d;retcode=%u;price=%.8f", (int)ok, g_retcode, g_price); }
      Reply(rid + ";" + cmd + ";" + res);
   }
}

int  OnInit()   { EventSetMillisecondTimer(500); WriteStatus(); return(INIT_SUCCEEDED); }
void OnDeinit(const int reason) { EventKillTimer(); }
void OnTimer()  { RunCommands(); static int c = 0; if(++c % 2 == 0) WriteStatus(); }
void OnTick()   { }
