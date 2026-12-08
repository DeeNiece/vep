#!/usr/bin/env python3
"""Score HMA TURN and VP STRATEGY rows from the VEPS log sheet and write the journal CSVs.
Usage: python3 -I score_hma_vp.py SHEET.xlsx CANDLES.json OUTDIR
  SHEET.xlsx   export of the Google Sheet (tabs r_hma and r_vp)
  CANDLES.json {"GBPJPY":{"t":[unix open times],"h":[highs],"l":[lows]}, ...}  30m bars, UTC
  OUTDIR       folder holding hma_signals.csv and vp_signals.csv (merged, never shrinks)
A row is re-scored only if its entry bar is inside the candle window. Older rows keep their stored result.
Times in the CSVs are Hong Kong time. See README_hma_vp.md for the rules."""
import sys, csv, json, re, os, datetime as dt, openpyxl
sheet, cfile, outdir = sys.argv[1:4]
C = json.load(open(cfile))
HK = 8 * 3600
EXCL = {("2026-12-07T04:00", "AUDUSD"): "2H alert, not M30",
        ("2026-12-07T08:30", "XAGUSD"): "user would not enter this buy"}
def pip(sym):
    if sym.endswith("JPY") or sym == "XAGUSD": return 0.01
    if sym in ("XAUUSD", "BTCUSD"): return 0.1
    return 0.0001
def hk(t): return dt.datetime.fromtimestamp(t + HK, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
def ts(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
wb = openpyxl.load_workbook(sheet, read_only=True, data_only=True)
def rows(n):
    return [r for r in wb[n].iter_rows(values_only=True) if r and r[0]][1:]
def window(sym, t0):
    c = C.get(sym)
    if not c: return None
    pts = [(t, h, l) for t, h, l in zip(c["t"], c["h"], c["l"]) if t >= t0]
    first = min(c["t"])
    return pts if first <= t0 else None   # None = entry bar is before the window
def read_old(path, keyf):
    if not os.path.exists(path): return {}
    with open(path, newline="", encoding="utf-8") as f: return {keyf(r): r for r in csv.DictReader(f)}
# ---------- HMA
hf = os.path.join(outdir, "hma_signals.csv")
hcols = ["signal_hkt","symbol","tf","side","price","atr_pips","zone","m30_in_scope","result_ATR_stop1.0","result_ATR_stop1.5","pips_stop1.0","pips_stop1.5","note"]
old = read_old(hf, lambda r: (r["signal_hkt"], r["symbol"], r["tf"]))
def hma_sim(pts, side, entry, atr, stop):
    peak = 0.0
    for t, hi, lo in pts:
        fav = (hi - entry) if side > 0 else (entry - lo)
        adv = (entry - lo) if side > 0 else (hi - entry)
        lvl = -stop * atr if peak < 0.5 * atr else max(-stop * atr, peak * 0.7)
        if -adv <= lvl: return lvl / atr
        peak = max(peak, fav)
    t, hi, lo = pts[-1]
    return ((hi + lo) / 2 - entry) * side / atr
for r in rows("r_hma"):
    recv, sym, tf, ev, price, atrp, zone = str(r[0]), r[2], str(int(float(r[3]))), str(r[4]), float(r[5]), float(r[12]), r[13]
    t = ts(recv); side = 1 if "BUY" in ev else -1
    shown = hk(int(round(t / 1800)) * 1800)   # signal time: the bar close, in HK time
    key = (shown, sym, tf)
    ex = EXCL.get((recv[:16], sym))
    scope = "yes" if tf == "30" and not ex else "no"
    note = ex or ("2H" if tf == "120" else ("4H" if tf == "240" else ""))
    res1 = res15 = ""
    if scope == "yes":
        pts = window(sym, int(t // 1800) * 1800)
        if pts:
            a = atrp * pip(sym)
            res1 = round(hma_sim(pts, side, price, a, 1.0), 2); res15 = round(hma_sim(pts, side, price, a, 1.5), 2)
            if key in old and old[key]["note"] and not note: note = old[key]["note"]
        elif key in old:
            res1, res15, note = old[key]["result_ATR_stop1.0"], old[key]["result_ATR_stop1.5"], old[key]["note"]
    pp = lambda v: "" if v == "" else round(float(v) * atrp, 1)   # result in ATR x ATR in pips = pips
    old[key] = dict(zip(hcols, [shown, sym, tf, "BUY" if side > 0 else "SELL", price, atrp, zone, scope, res1, res15, pp(res1), pp(res15), note]))
with open(hf, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, hcols); w.writeheader()
    for k in sorted(old): w.writerow(old[k])
# ---------- VP
vf = os.path.join(outdir, "vp_signals.csv")
vcols = ["signal_hkt","symbol","tf","side","setup","entry","sl","tp","risk_pips","zone","cvd","d1","max_run_R","status","closed_hkt","result_R_or_open_R","result_pips"]
oldv = read_old(vf, lambda r: (r["signal_hkt"], r["symbol"], r["tf"]))
for r in rows("r_vp"):
    recv, sym, ev, desc = str(r[0]), r[2], str(r[4]), str(r[15])
    g = lambda k: float(re.search(k + r":\s*([0-9.]+)", desc).group(1))
    e, sl, tp = g("Entry"), g("SL"), g("TP")
    t = ts(recv); side = 1 if "BUY" in ev else -1
    tf = re.search(r"\((\d+)\)", ev).group(1)
    shown = hk(int(round(t / 1800)) * 1800); key = (shown, sym, tf)
    R = abs(e - sl)
    row = [shown, sym, tf, "BUY" if side > 0 else "SELL", "VA BREAKOUT" if "BREAKOUT" in ev else "VA REVERSAL", e, sl, tp, round(R / pip(sym), 1), r[13], r[11], r[10]]
    pts = window(sym, int(t // 1800) * 1800)
    if pts:
        stop = -R; peak = 0.0; status = "open"; end = ""; res = None
        for tt, hi, lo in pts:
            fav = (hi - e) if side > 0 else (e - lo); adv = (e - lo) if side > 0 else (hi - e)
            if -adv <= stop:
                status = "stopped_at_" + ("entry" if stop == 0 else "-1R"); end = hk(tt + 1800); res = 0 if stop == 0 else -1; break
            peak = max(peak, fav)
            if peak >= 3 * R: status = "target_3R"; end = hk(tt + 1800); res = 3; break
            if peak >= R: stop = 0
        if res is None:
            tt, hi, lo = pts[-1]; res = round(((hi + lo) / 2 - e) * side / R, 2)
        row += [round(peak / R, 2), status, end, res, round(res * R / pip(sym), 1)]
    elif key in oldv:
        o = oldv[key]; row += [o["max_run_R"], o["status"], o["closed_hkt"], o["result_R_or_open_R"], o.get("result_pips", "")]
    else:
        row += ["", "unscored", "", "", ""]
    oldv[key] = dict(zip(vcols, row))
with open(vf, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, vcols); w.writeheader()
    for k in sorted(oldv): w.writerow(oldv[k])
print("HMA rows", len(old), "VP rows", len(oldv))
