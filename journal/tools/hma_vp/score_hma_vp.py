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
hcols = ["signal_hkt","symbol","tf","side","price","atr_pips","zone","edge_bars","scored","result_ATR","pips","status","note"]
old = {k: v for k, v in read_old(hf, lambda r: (r["signal_hkt"], r["symbol"], r["tf"])).items() if "result_ATR" in v}
def hma_sim(pts, side, entry, atr, pipsz, init=2.0, tgt=3.0, trail=1.5, be_at=1.0, be_pips=2.0):
    """Stop 2 ATR from entry, target 3 ATR, a live trailing stop 1.5 ATR behind the best price, and break-even:
    once the trade has been +1 ATR in profit the stop is at least entry +2 pips (in profit).
    stop = max(initial stop, break-even stop, best - 1.5 ATR) for a buy, mirrored for a sell.
    30m wicks count. A bar is checked against the stop first (using the best price of the earlier bars), then the target."""
    best = entry
    for t, hi, lo in pts:
        move = (best - entry) * side
        cands = [entry - side * init * atr, best - side * trail * atr]
        if move >= be_at * atr: cands.append(entry + side * be_pips * pipsz)
        stop = max(cands) if side > 0 else min(cands)
        if (lo <= stop) if side > 0 else (hi >= stop):
            v = (stop - entry) * side / atr
            return v, ("stop" if v <= -init + 1e-9 else ("be" if (move >= be_at * atr and abs(v - be_pips * pipsz / atr) < 1e-9) else "trail"))
        if ((hi - entry) if side > 0 else (entry - lo)) >= tgt * atr: return tgt, "target"
        best = max(best, hi) if side > 0 else min(best, lo)
    t, hi, lo = pts[-1]
    return ((hi + lo) / 2 - entry) * side / atr, "open"
hma_rows = rows("r_hma")
for r in hma_rows:
    recv, sym, tf, ev, price, atrp, zone = str(r[0]), r[2], str(int(float(r[3]))), str(r[4]), float(r[5]), float(r[12]), r[13]
    t = ts(recv); side = 1 if "BUY" in ev else -1
    shown = hk(int(round(t / 1800)) * 1800)   # signal time: the bar close, in HK time
    em = re.search(r"after EDGE EXH \w+, (\d+)/8", str(r[15] or ""))
    edge = int(em.group(1)) if em else ""
    key = (shown, sym, tf)
    ex = EXCL.get((recv[:16], sym))
    scope = "yes" if tf in ("30", "120", "240") and not ex else "no"
    note = ex or ("2H" if tf == "120" else ("4H" if tf == "240" else ""))
    if tf == "240" and any(str(q[2]) == sym and str(int(float(q[3]))) == "120" and abs(ts(str(q[0])) - t) < 120 and (("BUY" in str(q[4])) == ("BUY" in ev)) for q in hma_rows):
        scope = "no"; note = "same alert as the 2H row"
    res = pips = status = ""
    if scope == "yes":
        pts = window(sym, int(t // 1800) * 1800)
        if pts:
            a = atrp * pip(sym)
            v, status = hma_sim(pts, side, price, a, pip(sym))
            res = round(v, 2); pips = round(v * atrp, 1)
            if key in old and old[key]["note"] and not note: note = old[key]["note"]
        elif key in old:
            res, pips, status, note = old[key]["result_ATR"], old[key]["pips"], old[key]["status"], old[key]["note"]
    old[key] = dict(zip(hcols, [shown, sym, tf, "BUY" if side > 0 else "SELL", price, atrp, zone, edge, scope, res, pips, status, note]))
with open(hf, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, hcols); w.writeheader()
    for k in sorted(old): w.writerow(old[k])
# ---------- HMA+CVD (MA+HMA+CVD indicator, tab r_hmacvd; scored from 11 Dec 13:30 HKT)
cf = os.path.join(outdir, "hmacvd_signals.csv")
ccols = ["signal_hkt","symbol","tf","side","price","atr_pips","delay_bars","scored","result_ATR","pips","status","note"]
oldc = read_old(cf, lambda r: (r["signal_hkt"], r["symbol"], r["tf"], r["side"]))
def atr_map(tab):
    m = {}
    if tab in wb.sheetnames:
        for r in rows(tab):
            try: m[(r[2], int(round(ts(str(r[0])) / 1800)))] = float(r[11])
            except Exception: pass
    return m
ATRM = {"30": atr_map("r_bars30"), "120": atr_map("r_bars2h"), "240": atr_map("r_bars4h")}   # the VEPS ATR for the same bar
CSTART = "2026-12-11T05:30"        # 13:30 HKT
crows = rows("r_hmacvd") if "r_hmacvd" in wb.sheetnames else []
for r in crows:
    recv, sym, tf, ev = str(r[0]), r[2], str(int(float(r[3]))), str(r[4])
    if recv[:16] < CSTART or ("BUY" not in ev and "SELL" not in ev): continue     # MA cross and plain HMA rows are not scored
    t = ts(recv); side = 1 if "BUY" in ev else -1; price = float(r[5])
    shown = hk(int(round(t / 1800)) * 1800)
    dm = re.search(r"(\d+) bars? after the turn", str(r[15] or "")); delay = dm.group(1) if dm else ""
    key = (shown, sym, tf, "BUY" if side > 0 else "SELL")
    bk = int(round(t / 1800)); atrp = ATRM.get(tf, {}).get((sym, bk)); atr_note = ""
    if not atrp:      # the bar-close row for this bar is missing: use the closest earlier ATR from the last 2 hours
        for back in range(1, 5):
            atrp = ATRM.get(tf, {}).get((sym, bk - back))
            if atrp: atr_note = "ATR from %d bar(s) earlier" % back; break
    scope = "yes" if tf in ("30", "120", "240") and atrp else "no"
    note = "2H" if tf == "120" else ("4H" if tf == "240" else "")
    if atr_note: note = (note + "; " if note else "") + atr_note
    if not atrp: note = "no ATR in the sheet for this bar"
    if tf == "240" and any(str(q[2]) == sym and str(int(float(q[3]))) == "120" and abs(ts(str(q[0])) - t) < 120 and (("BUY" in str(q[4])) == (side > 0)) for q in crows):
        scope = "no"; note = "same alert as the 2H row"
    res = pips = status = ""
    if scope == "yes":
        pts = window(sym, int(t // 1800) * 1800)
        if pts:
            a = atrp * pip(sym)
            v, status = hma_sim(pts, side, price, a, pip(sym))
            res = round(v, 2); pips = round(v * atrp, 1)
        elif key in oldc:
            res, pips, status = oldc[key]["result_ATR"], oldc[key]["pips"], oldc[key]["status"]
    oldc[key] = dict(zip(ccols, [shown, sym, tf, key[3], price, atrp or "", delay, scope, res, pips, status, note]))
with open(cf, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, ccols); w.writeheader()
    for k in sorted(oldc): w.writerow(oldc[k])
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
print("HMA rows", len(old), "HMA+CVD rows", len(oldc), "VP rows", len(oldv))
