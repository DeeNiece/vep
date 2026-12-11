# HMA and VP scoring (journal tab "HMA and VP")
Run by the daily task (00:00 HKT). Inputs: an export of the Google Sheet "VEPS_Alert_Log_TEST" (tabs r_hma and r_vp) and 30m candles for the symbols with recent signals.
Outputs: journal/data/hma_signals.csv and journal/data/vp_signals.csv (the tab reads them directly).

Steps:
1. Download the sheet as xlsx (Drive download_file_content, export type application/vnd.openxmlformats-officedocument.spreadsheetml.sheet; file id 11y50cW02t040SohEx_J1STa-ywIJCLxiuVlN3KfuFWA).
2. List the symbols in r_hma (tf 30) and r_vp rows from the last 4 days. For each, call the TradingView ohlcv tool, symbol PEPPERSTONE:<SYMBOL>, interval 30m, count 200, format columns. Keep t (unix open time), h, l. If a result is saved to a file, read it with python, do not retype it.
3. Write candles.json as {"SYMBOL":{"t":[...],"h":[...],"l":[...]}} and run: python3 -I score_hma_vp.py SHEET.xlsx candles.json journal/data
4. Commit journal/data/*.csv and push to main.

Rules used (assumptions, not alert rules):
- HMA: no stop or target in the alert. Entry is the alert price, the first bar is the one after the alert. The user trades 3:2 with a live trailing stop and break-even: stop 2 ATR from entry, target 3 ATR, trailing stop 1.5 ATR behind the best price so far, and once the trade has been +1 ATR in profit the stop is at least entry +2 pips. The stop is the best of the three (max for a buy, min for a sell). 30m wicks count; a bar is checked against the stop first (using the best price of earlier bars), then the target. Only tf 30 rows are scored. The EXCL list in the script holds rows to leave out. Columns: edge_bars (bars after EDGE EXH, 0 to 8, read from the alert text), scored (yes or no), result_ATR, pips, status (target, be, trail, stop or open). tf 30, 120 and 240 rows are all scored with the 30m candles; ATR is the ATR of the alert's own timeframe. A 4H alert at the same time as a 2H alert on the same symbol and side is the same trade and is marked scored no.
- VP: the alert's own SL and TP. Stop moves to entry after +1R, target 3R. The 1.5R trail is not modelled.
- Rows older than the candle window keep their stored result.
- Pips: JPY pairs and XAGUSD 0.01, XAUUSD and BTCUSD 0.1, others 0.0001.
- Pips: HMA pips = result in ATR x alert ATR in pips. VP pips = R x risk in pips.
- Times in the CSVs are Hong Kong time.

## Candle cache (added 10 Dec)
`journal/data/candles_cache.json` holds the 30m highs and lows already fetched. The nightly run only fetches the last 60 bars per symbol from TradingView (ohlcv, interval 30m, count 60), writes them as NEW.json, runs `merge_candles.py journal/data/candles_cache.json NEW.json`, then passes the cache to score_hma_vp.py and daily_report.py as the candles file. A symbol that is new to the cache needs count 200 once.


## HMA + CVD (hmacvd_signals.csv)

Source: the sheet tab `r_hmacvd`, filled by the MA+HMA+CVD indicator (events "HMA+CVD BUY" and "HMA+CVD SELL"). The MA cross and plain HMA rows in that tab are logged but not scored.
- Scored from 11 Dec 2026 13:30 HK onwards.
- Same rule as the HMA table: stop 2 ATR, target 3 ATR, 1.5 ATR live trailing stop, break-even (+2 pips after +1 ATR), 30m wicks.
- The alert has no ATR, so the ATR comes from the VEPS bar-close row of the same symbol and bar (`r_bars30`, `r_bars2h`, `r_bars4h`). If that row is missing, the closest earlier ATR within 2 hours is used and the note says so.
- `delay_bars` is how many bars after the HMA turn the CVD agreed (0 = on the turn bar).
- The same signal received twice is counted once. A 4H row at the same time as a 2H row is not counted again.
- `daily_report.py` scores the same rows into the report tables "HMA+CVD M30" and "HMA+CVD 2H and 4H".
