//+------------------------------------------------------------------+
//| Aurivex bridge EA: talks to Aurivex through plain files in the   |
//| terminal's Common\Files folder (no Python IPC, no DLL).          |
//| status: aurivex_status.txt every 2 s. Commands: aurivex_cmd.txt  |
//|   BUY|SELL;symbol;volume;sl;tp;clientId   CLOSE;ticket           |
//|   MODIFY;ticket;sl;tp   PARTIAL;ticket;volume                     |
//| results appended to aurivex_out.txt                               |
//+------------------------------------------------------------------+
#property strict
#include <Trade\Trade.mqh>
CTrade trade;

int OnInit() { EventSetTimer(2); trade.SetDeviationInPoints(50); return(INIT_SUCCEEDED); }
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
         ok = (p[0] == "BUY") ? trade.Buy(vol, sym, 0.0, sl, tp, p[5]) : trade.Sell(vol, sym, 0.0, sl, tp, p[5]);
         Reply(StringFormat("%s;%s;ok=%d;retcode=%u;ticket=%I64u;price=%.5f;msg=%s", p[0], p[5], (int)ok, trade.ResultRetcode(), trade.ResultOrder(), trade.ResultPrice(), trade.ResultRetcodeDescription()));
      }
      else if(p[0] == "CLOSE" && k >= 2)
      { ok = trade.PositionClose((ulong)StringToInteger(p[1])); Reply(StringFormat("CLOSE;%s;ok=%d;retcode=%u;msg=%s", p[1], (int)ok, trade.ResultRetcode(), trade.ResultRetcodeDescription())); }
      else if(p[0] == "MODIFY" && k >= 4)
      { ok = trade.PositionModify((ulong)StringToInteger(p[1]), StringToDouble(p[2]), StringToDouble(p[3])); Reply(StringFormat("MODIFY;%s;ok=%d;retcode=%u", p[1], (int)ok, trade.ResultRetcode())); }
      else if(p[0] == "PARTIAL" && k >= 3)
      { ok = trade.PositionClosePartial((ulong)StringToInteger(p[1]), StringToDouble(p[2])); Reply(StringFormat("PARTIAL;%s;ok=%d;retcode=%u", p[1], (int)ok, trade.ResultRetcode())); }
   }
}

void OnTimer() { RunCommands(); WriteStatus(); }
void OnTick() { }
