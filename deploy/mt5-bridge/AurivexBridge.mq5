//+------------------------------------------------------------------+
//| Aurivex bridge EA: talks to Aurivex through plain files in the   |
//| terminal's Common\Files folder (no Python IPC, no DLL).          |
//| status: aurivex_status.txt every 2 s. Commands: aurivex_cmd.txt  |
//|   BUY|SELL;symbol;volume;sl;tp;clientId   CLOSE;ticket           |
//|   MODIFY;ticket;sl;tp   PARTIAL;ticket;volume                     |
//| results appended to aurivex_out.txt                               |
//+------------------------------------------------------------------+
#property strict
// No #include: plain OrderSend, so it compiles on a fresh terminal without the standard library.
uint   g_retcode = 0;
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
   rq.action = TRADE_ACTION_DEAL; rq.symbol = sym; rq.volume = vol; rq.deviation = 50; rq.comment = cmt;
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
   rq.action = TRADE_ACTION_SLTP; rq.position = ticket; rq.symbol = PositionGetString(POSITION_SYMBOL); rq.sl = sl; rq.tp = tp;
   return Send(rq);
}

int OnInit() { EventSetTimer(2); WriteStatus(); return(INIT_SUCCEEDED); }
void OnDeinit(const int reason) { EventKillTimer(); }

void WriteStatus()
{
   int h = FileOpen("aurivex_status.txt", FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   FileWriteString(h, StringFormat("login=%I64d;server=%s;connected=%d;trade_allowed=%d;balance=%.2f;equity=%.2f;margin_free=%.2f;currency=%s;leverage=%I64d;positions=%d;time=%s\n",
      AccountInfoInteger(ACCOUNT_LOGIN), AccountInfoString(ACCOUNT_SERVER), (int)TerminalInfoInteger(TERMINAL_CONNECTED),
      (int)TerminalInfoInteger(TERMINAL_TRADE_ALLOWED), AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY),
      AccountInfoDouble(ACCOUNT_MARGIN_FREE), AccountInfoString(ACCOUNT_CURRENCY), AccountInfoInteger(ACCOUNT_LEVERAGE),
      PositionsTotal(), TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS)));
   for(int i = 0; i < PositionsTotal(); i++)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      FileWriteString(h, StringFormat("pos=%I64u;symbol=%s;type=%d;volume=%.2f;open=%.5f;sl=%.5f;tp=%.5f;price=%.5f;profit=%.2f;comment=%s\n",
         t, PositionGetString(POSITION_SYMBOL), (int)PositionGetInteger(POSITION_TYPE), PositionGetDouble(POSITION_VOLUME),
         PositionGetDouble(POSITION_PRICE_OPEN), PositionGetDouble(POSITION_SL), PositionGetDouble(POSITION_TP),
         PositionGetDouble(POSITION_PRICE_CURRENT), PositionGetDouble(POSITION_PROFIT), PositionGetString(POSITION_COMMENT)));
   }
   FileClose(h);
}

void Reply(string line)
{
   int h = FileOpen("aurivex_out.txt", FILE_READ | FILE_WRITE | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   FileSeek(h, 0, SEEK_END);
   FileWriteString(h, line + "\n");
   FileClose(h);
}

void RunCommands()
{
   if(!FileIsExist("aurivex_cmd.txt", FILE_COMMON)) return;
   int h = FileOpen("aurivex_cmd.txt", FILE_READ | FILE_TXT | FILE_COMMON | FILE_ANSI);
   if(h == INVALID_HANDLE) return;
   string lines[]; int n = 0;
   while(!FileIsEnding(h)) { string l = FileReadString(h); if(StringLen(l) > 0) { ArrayResize(lines, n + 1); lines[n++] = l; } }
   FileClose(h);
   FileDelete("aurivex_cmd.txt", FILE_COMMON);
   for(int i = 0; i < n; i++)
   {
      string p[]; int k = StringSplit(lines[i], ';', p);
      if(k < 1) continue;
      bool ok = false;
      if((p[0] == "BUY" || p[0] == "SELL") && k >= 6)
      {
         string sym = p[1]; double vol = StringToDouble(p[2]), sl = StringToDouble(p[3]), tp = StringToDouble(p[4]);
         SymbolSelect(sym, true);
         ok = Market(p[0] == "BUY", sym, vol, sl, tp, p[5]);
         Reply(StringFormat("%s;%s;ok=%d;retcode=%u;ticket=%I64u;price=%.5f", p[0], p[5], (int)ok, g_retcode, g_order, g_price));
      }
      else if(p[0] == "CLOSE" && k >= 2)
      { ok = ClosePos((ulong)StringToInteger(p[1]), 0); Reply(StringFormat("CLOSE;%s;ok=%d;retcode=%u", p[1], (int)ok, g_retcode)); }
      else if(p[0] == "MODIFY" && k >= 4)
      { ok = ModifyPos((ulong)StringToInteger(p[1]), StringToDouble(p[2]), StringToDouble(p[3])); Reply(StringFormat("MODIFY;%s;ok=%d;retcode=%u", p[1], (int)ok, g_retcode)); }
      else if(p[0] == "PARTIAL" && k >= 3)
      { ok = ClosePos((ulong)StringToInteger(p[1]), StringToDouble(p[2])); Reply(StringFormat("PARTIAL;%s;ok=%d;retcode=%u", p[1], (int)ok, g_retcode)); }
   }
}

void OnTimer() { RunCommands(); WriteStatus(); }
void OnTick() { }
