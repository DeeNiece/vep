# Sheet sync (tabs Alerts, 4H alerts, Study, Trades and analysis)
Run nightly after the HMA and VP step. Needs only the sheet export, no candles.
1. Download the sheet as xlsx (file id 11y50cW02t040SohEx_J1STa-ywIJCLxiuVlN3KfuFWA, Drive download_file_content, export type application/vnd.openxmlformats-officedocument.spreadsheetml.sheet).
2. python3 -I journal/tools/sheet_sync/sync_from_sheet.py SHEET.xlsx journal/data
It appends new alerts and re-marks running ones. It never deletes old rows. Idempotent: running twice adds nothing.

What it writes:
- data/alerts.csv: every M30 tier alert in tab r_signals30 (entry, stop, target parsed from the alert text).
- data/fourh.json: 4H alerts from r_signals4h. Best/worst run until the opposite 4H alert on the same symbol. Pips: JPY 0.01, forex 0.0001, gold 1.0, silver 0.1, BTC 1.0.
- data/study_4h.json: 4H alerts scored on M30 closes from r_bars30 (first close beyond stop or target wins, stop counts first). Giveback 30% after +1R. Pips: gold 0.1, silver 0.01, JPY 0.01, forex 0.0001, BTC 1.0.
- The Analysis charts read fourh.json and alerts.csv, so they update with them.

Not automatic: the written findings and method text on the 4H and Study tabs (last written 20 Nov and 1 Dec), trades.enc.json (locked, see tools/lock_trades/README.md), bias scans, BTC notes, fourh_recent.json, scorecard.csv and study_edge/study_stops.
Limits: closes only, so a stop or target touched between two closes can be missed. The sheet starts on 30 Nov, so 20 to 29 Nov has no rows.
