#!/usr/bin/env python3
"""Daily report of how the alerts did (HMA, VP, tiers 1-3) for one Hong Kong day.
Usage: python3 -I daily_report.py SHEET.xlsx CANDLES.json HK_DATE OUTDIR [NOTES.json]
  HK_DATE  e.g. 2026-12-09 (the report covers 00:00 to 24:00 HKT of that day)
  CANDLES  {"SYMBOL":{"t":[unix open],"h":[...],"l":[...]}} 30m bars, UTC, covering from the first alert of the day to now
  NOTES    optional {"headline": str, "why": [str], "market": [str], "sources": [{"title","url"}]} written by the person or agent
Writes OUTDIR/reports/HK_DATE.json and OUTDIR/reports/index.json.
Scoring rules (keep in sync with tools/hma_vp/score_hma_vp.py):
 HMA: stop 2 ATR, target 3 ATR, trailing stop 1.5 ATR behind best price, break-even +2 pips after +1 ATR. Result in ATR.
 VP and tiers: the alert's own Entry, SL, TP. Stop moves to entry after +1R. Target is the alert TP. Result in R.
 30m wicks count; a candle is checked against the stop first. Results are floating for trades still open."""
import sys, os, re, json, datetime as dt, collections, openpyxl
sheet, cfile, date, outdir = sys.argv[1:5]
notes = json.load(open(sys.argv[5], encoding="utf-8")) if len(sys.argv) > 5 else {}
C = json.load(open(cfile))
HK = dt.timedelta(hours=8)
d0 = dt.datetime.fromisoformat(date)            # HK midnight
start, end = d0 - HK, d0 - HK + dt.timedelta(days=1)   # in UTC
wb = openpyxl.load_workbook(sheet, read_only=True, data_only=True)
def rows(n): return [r for r in wb[n].iter_rows(values_only=True) if r and r[0]][1:]
def utc(s): return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).replace(tzinfo=None)
def pip(s):
    if s.endswith("JPY") or s == "XAGUSD": return 0.01
    if s in ("XAUUSD", "BTCUSD"): return 0.1
    return 0.0001
def pts_for(sym, t):
    c = C.get(sym)
    if not c: return None
    t0 = int(t.replace(tzinfo=dt.timezone.utc).timestamp() // 1800) * 1800
    if min(c["t"]) > t0: return None
    return [(tt, h, l) for tt, h, l in zip(c["t"], c["h"], c["l"]) if tt >= t0]
def hma_sim(pts, side, entry, atr, pipsz, init=2.0, tgt=3.0, trail=1.5, be_at=1.0, be_pips=2.0):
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
def r_sim(pts, side, e, sl, tp):
    R = abs(e - sl); stop = -R; peak = 0.0
    for t, hi, lo in pts:
        fav = (hi - e) if side > 0 else (e - lo); adv = (e - lo) if side > 0 else (hi - e)
        if -adv <= stop: return (0 if stop == 0 else -1), ("be" if stop == 0 else "stop")
        peak = max(peak, fav)
        if peak >= abs(tp - e): return abs(tp - e) / R, "target"
        if peak >= R: stop = 0
    t, hi, lo = pts[-1]
    return ((hi + lo) / 2 - e) * side / R, "open"
def levels(d):
    g = lambda k: re.search(k + r":\**\s*([0-9.]+)", d)
    return [float(g(k).group(1)) if g(k) else None for k in ("Entry", "(?:PSL|SL)", "(?:PTP|TP)")]
def hk(r): return (utc(r[0]) + HK).strftime("%H:%M")
cats = collections.OrderedDict((k, dict(unit=u, trades=[])) for k, u in [
    ("HMA M30", "ATR"), ("HMA 2H and 4H", "ATR"), ("HMA+CVD M30", "ATR"), ("HMA+CVD 2H and 4H", "ATR"), ("VP M30", "R"), ("VP 2H and 4H", "R"),
    ("Tier 1 M30", "R"), ("Tier 2 M30", "R"), ("Tier 3 M30", "R")])
unscored = 0; seen = set()
def add(cat, r, sym, side, v, st):
    cats[cat]["trades"].append(dict(time=hk(r), symbol=sym, side="BUY" if side > 0 else "SELL", result=round(v, 2), status=st))
for r in rows("r_hma"):
    t = utc(r[0])
    if not (start <= t < end): continue
    sym, tf, side = r[2], int(float(r[3])), (1 if "BUY" in str(r[4]) else -1)
    key = (sym, hk(r), side)
    if tf == 240 and key in seen: continue      # same alert as the 2H row
    seen.add(key)
    p = pts_for(sym, t)
    if not p: unscored += 1; continue
    v, st = hma_sim(p, side, float(r[5]), float(r[12]) * pip(sym), pip(sym))
    add("HMA M30" if tf == 30 else "HMA 2H and 4H", r, sym, side, v, st)
def atr_map(tab):
    m = {}
    for r in rows(tab):
        try: m[(r[2], int(round((utc(r[0]) - dt.datetime(1970, 1, 1)).total_seconds() / 1800)))] = float(r[11])
        except Exception: pass
    return m
ATRM = {30: atr_map("r_bars30"), 120: atr_map("r_bars2h"), 240: atr_map("r_bars4h")}
cvd_rows = rows("r_hmacvd") if "r_hmacvd" in wb.sheetnames else []
cseen = set()
for r in cvd_rows:
    t = utc(r[0]); ev = str(r[4])
    if not (start <= t < end) or ("BUY" not in ev and "SELL" not in ev): continue
    if t < dt.datetime(2026, 12, 11, 5, 30): continue                # HMA+CVD scoring starts at 13:30 HKT on 11 Dec, as on the journal tab
    sym, tf, side = r[2], int(float(r[3])), (1 if "BUY" in ev else -1)
    key = (sym, hk(r), side, tf)
    if key in cseen: continue                    # the same signal received twice
    cseen.add(key)
    if tf == 240 and (sym, hk(r), side, 120) in cseen: continue      # same alert as the 2H row
    bk = int(round((t - dt.datetime(1970, 1, 1)).total_seconds() / 1800))
    atrp = next((ATRM[tf][(sym, bk - b)] for b in range(0, 5) if (sym, bk - b) in ATRM.get(tf, {})), None)   # missing bar-close row: closest earlier ATR (2 hours at most)
    p = pts_for(sym, t)
    if not p or not atrp: unscored += 1; continue
    v, st = hma_sim(p, side, float(r[5]), atrp * pip(sym), pip(sym))
    add("HMA+CVD M30" if tf == 30 else "HMA+CVD 2H and 4H", r, sym, side, v, st)
for n, label in (("r_vp", "VP"), ("r_signals30", "Tier")):
    for r in rows(n):
        t = utc(r[0])
        if not (start <= t < end): continue
        sym, ev, d = r[2], str(r[4]), str(r[15] or "")
        side = 1 if "BUY" in ev.split("—")[0] else -1
        e, sl, tp = levels(d)
        if None in (e, sl, tp): continue
        p = pts_for(sym, t)
        if not p: unscored += 1; continue
        v, st = r_sim(p, side, e, sl, tp)
        if label == "VP":
            tf = int(float(r[3])); add("VP M30" if tf == 30 else "VP 2H and 4H", r, sym, side, v, st)
        else:
            m = re.search(r"TIER (\d)", ev)
            if m: add("Tier %s M30" % m.group(1), r, sym, side, v, st)
tables = []
for k, c in cats.items():
    T = c["trades"]
    if not T: continue
    tables.append(dict(name=k, unit=c["unit"], signals=len(T), in_profit=sum(1 for x in T if x["result"] > 0),
                       net=round(sum(x["result"] for x in T), 2), status=dict(collections.Counter(x["status"] for x in T)), trades=T))
# health
now = max(utc(r[0]) for r in rows("r_bars30"))
errs = [r for r in rows("errors") if utc(r[0]) >= now - dt.timedelta(hours=24) and str(r[1]).startswith("denied") and not (len(r) > 3 and str(r[3]) == "replayed")]   # rows already moved back by replayErrors are not a live problem
l4 = rows("r_log4h"); l4last = utc(l4[-1][0]) if l4 else None
health = dict(denied_rows_24h=len(errs), last_bar_row_hkt=(now + HK).strftime("%Y-%m-%d %H:%M"),
              log4h_last_row_hkt=(l4last + HK).strftime("%Y-%m-%d %H:%M") if l4last else None,
              log4h_stale=bool(l4last is None or now - l4last > dt.timedelta(hours=12)), unscored_signals=unscored)
rep = dict(date=date, window_hkt="%s 00:00 to %s" % (date, ("24:00" if now >= end else (now + HK).strftime("%H:%M"))),
           partial=bool(now < end), generated_hkt=(dt.datetime.utcnow() + HK).strftime("%Y-%m-%d %H:%M"),
           headline=notes.get("headline", ""), why=notes.get("why", []), market=notes.get("market", []), sources=notes.get("sources", []),
           tables=tables, health=health,
           method="HMA scored with a stop of 2 ATR, target 3 ATR, a 1.5 ATR live trailing stop and break-even (+2 pips after +1 ATR). VP and tier alerts use the alert's own SL and TP, with the stop moved to entry after +1R. 30m wicks count. Open trades show the floating result at the time of the report.")
os.makedirs(os.path.join(outdir, "reports"), exist_ok=True)
json.dump(rep, open(os.path.join(outdir, "reports", date + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
ip = os.path.join(outdir, "reports", "index.json")
idx = json.load(open(ip)) if os.path.exists(ip) else []
if date not in idx: idx.append(date)
json.dump(sorted(idx, reverse=True), open(ip, "w"))
print("report", date, [(t["name"], t["signals"], t["net"]) for t in tables], health)
