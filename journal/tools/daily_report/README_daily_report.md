# Daily report (top of the Alerts tab)
Written every night by the 00:00 HKT task for the Hong Kong day that just ended. Read it in the morning.
Steps (after the HMA and VP step, same sheet export):
1. HK date = the day that just ended, for example run at 00:07 on 10 Dec -> 2026-12-09.
2. Candles: for every symbol with a row on that day in r_hma, r_vp or r_signals30 (any timeframe), get 30m candles (TradingView ohlcv, PEPPERSTONE:<SYMBOL>, count 200, columns) and build candles.json {"SYM":{"t":[],"h":[],"l":[]}}. If a result is saved to a file, parse it with python.
3. Write notes.json: {"headline": one sentence, "why": [2 to 4 short facts from the tables: which alerts worked or lost, by direction and symbol, ranges, trends], "market": [2 to 4 short facts: central bank decisions and major data due in the next 24 hours with their HK times (use web search and the TradingView economic calendar), plus anything that moved the day], "sources": [{"title","url"}]}. Plain words, no advice, no predictions, say when a number is from a stored page.
4. Run: python3 -I journal/tools/daily_report/daily_report.py SHEET.xlsx candles.json HK_DATE journal/data notes.json
It writes journal/data/reports/HK_DATE.json and index.json; the page reads them. Re-running a date replaces its report.
Rules are in the script header; keep them in sync with tools/hma_vp/score_hma_vp.py.
