#!/usr/bin/env python3
"""Update the journal tabs Alerts, 4H alerts, Study and Analysis from the log sheet.
Usage: python3 -I sync_from_sheet.py SHEET.xlsx DATA_DIR
Reads tabs r_signals30, r_signals4h and r_bars30 (M30 closes). Writes in DATA_DIR:
  alerts.csv   (new M30 tier alerts appended)
  fourh.json   (new 4H alerts appended, best/worst computed to the opposite alert)
  study_4h.json (new 4H alerts appended, log rows re-marked on M30 closes, asof updated)
Only closes are available in the sheet, so a touch of a stop or target between two closes can be missed."""
import sys, os, re, csv, json, datetime as dt, collections, openpyxl
sheet, D = sys.argv[1:3]
HK = dt.timedelta(hours=8)
wb = openpyxl.load_workbook(sheet, read_only=True, data_only=True)
def rows(n): return [r for r in wb[n].iter_rows(values_only=True) if r and r[0]][1:]
def utc(s): return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).replace(tzinfo=None)
def hk_of(r, step=30):                      # alert time in HK, rounded to the nearest 30 min
    t = utc(r[0]) + HK
    m = round((t.hour * 60 + t.minute) / step) * step
    return t.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(minutes=m)
def num(p, d):
    m = re.search(p, d); return float(m.group(1)) if m else None
def levels(d):
    return (num(r"Entry:\**\s*([0-9.]+)", d), num(r"(?:PSL|SL):\**\s*([0-9.]+)", d), num(r"(?:PTP|TP):\**\s*([0-9.]+)", d))
def pipsize(sym, mode):
    if sym.endswith("JPY"): return 0.01
    if sym == "XAUUSD": return 1.0 if mode == "fourh" else 0.1
    if sym == "XAGUSD": return 0.1 if mode == "fourh" else 0.01
    if sym == "BTCUSD": return 1.0
    return 0.0001
def parse(r):
    ev = str(r[4]); d = str(r[15] or "")
    tier = int(re.search(r"TIER (\d)", ev).group(1))
    buy = "BUY" in ev.split("—")[0]
    e, sl, tp = levels(d)
    kind = re.sub(r"\s+—.*", "", ev)
    kind = re.sub(r"[^\x00-\x7f]", "", kind).replace("  ", " ")
    kind = re.sub(r"\((BUY|SELL)\)", "", kind); kind = re.sub(r"\b(BUY|SELL)\b", "", kind)
    kind = re.sub(r"\|\s*CAUTION\s*\|", "|", kind) if False else kind
    caution = "CAUTION" in ev
    kind = re.sub(r"\|\s*CAUTION\s*", "", kind); kind = re.sub(r"\s+", " ", kind).strip(" |")
    if caution: kind += " (CAUTION)"
    lag = re.search(r"after (\d+) candle", d)
    return dict(sym=r[2], tier=tier, dir="buy" if buy else "sell", entry=e, sl=sl, tp=tp, kind=kind, caution=caution,
                lag=("after %s candles" % lag.group(1)) if lag else 0, desc=d)
# ---------- closes from the M30 log
closes = collections.defaultdict(list)
for r in rows("r_bars30"):
    t = r[1] if isinstance(r[1], dt.datetime) else dt.datetime.fromisoformat(str(r[1]))
    closes[r[2]].append((t, float(r[4])))
for k in closes: closes[k].sort()
def path_after(sym, t0):
    return [(t, p) for t, p in closes.get(sym, []) if t > t0]
# ---------- Alerts tab: alerts.csv
af = os.path.join(D, "alerts.csv")
with open(af, newline="", encoding="utf-8") as f: old = list(csv.DictReader(f))
seen = {(a["date"], a["fired_hk"], a["tier"], a["symbol"], a["dir"]) for a in old}
cols = ["date", "fired_hk", "tier", "symbol", "dir", "entry", "stop", "target", "note"]
add = 0
for r in rows("r_signals30"):
    p = parse(r)
    if None in (p["entry"], p["sl"], p["tp"]): continue
    t = hk_of(r)
    key = (t.strftime("%Y-%m-%d"), t.strftime("%H:%M"), "T%d" % p["tier"], p["sym"], p["dir"].capitalize())
    if key in seen: continue
    seen.add(key); add += 1
    old.append(dict(zip(cols, [key[0], key[1], key[2], p["sym"], p["dir"].capitalize(), p["entry"], p["sl"], p["tp"],
                               "from sheet log" + (", CAUTION counter-trend" if p["caution"] else "")])))
old.sort(key=lambda a: (a["date"], a["fired_hk"]))
with open(af, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(old)
print("alerts.csv +%d" % add)
# ---------- 4H alerts: gather
fh = [dict(parse(r), t=hk_of(r, 60), raw=r) for r in rows("r_signals4h")]
fh = [a for a in fh if None not in (a["entry"], a["sl"], a["tp"])]
fh.sort(key=lambda a: a["t"])
now_note = max((t for v in closes.values() for t, _ in v), default=None)
def fmt_t(t): return "%d %s %02d:%02d" % (t.day, t.strftime("%b"), t.hour, t.minute)
# ---------- fourh.json
ff = os.path.join(D, "fourh.json")
F = json.load(open(ff, encoding="utf-8"))
have = {(a["hk"], a["sym"], a["tier"], a["dir"]) for a in F["alerts"]}
n4 = 0
for i, a in enumerate(fh):
    key = (a["t"].strftime("%Y-%m-%d %H:%M"), a["sym"], a["tier"], a["dir"])
    if key in have: continue
    # flip = next 4H alert on the same symbol in the opposite direction
    nxt = next((b for b in fh[i + 1:] if b["sym"] == a["sym"] and b["dir"] != a["dir"]), None)
    end = nxt["t"] if nxt else None
    ps = pipsize(a["sym"], "fourh"); sg = 1 if a["dir"] == "buy" else -1
    pth = [(t, p) for t, p in path_after(a["sym"], a["t"]) if end is None or t <= end]
    mfe = max([(p - a["entry"]) * sg / ps for _, p in pth] + [0]); mae = max([-(p - a["entry"]) * sg / ps for _, p in pth] + [0])
    last = pth[-1][1] if pth else a["entry"]
    hours = ((end or (pth[-1][0] if pth else a["t"])) - a["t"]).total_seconds() / 3600
    F["alerts"].append(dict(hk=key[0], sym=a["sym"], tier=a["tier"], dir=a["dir"], kind=a["kind"], entry=a["entry"], sl=a["sl"], tp=a["tp"],
        stop_pips=round(abs(a["entry"] - a["sl"]) / ps, 1), mv_flip=round((last - a["entry"]) * sg / ps, 1), mfe_flip=round(mfe, 1),
        mae_flip=round(mae, 1), mae_pre_flip=None, flip_open=end is None, flip_end=end.strftime("%Y-%m-%d %H:%M") if end else None,
        flip_hours=round(hours, 1), h_peak_flip=None, context="CAUTION counter-trend" if a["caution"] else None, source="sheet log (M30 closes)"))
    have.add(key); n4 += 1
# re-mark flip_open rows that came from the sheet
for x in F["alerts"]:
    if x.get("source") != "sheet log (M30 closes)" or not x["flip_open"]: continue
    t0 = dt.datetime.strptime(x["hk"], "%Y-%m-%d %H:%M"); ps = pipsize(x["sym"], "fourh"); sg = 1 if x["dir"] == "buy" else -1
    pth = path_after(x["sym"], t0)
    if pth:
        x["mfe_flip"] = round(max([(p - x["entry"]) * sg / ps for _, p in pth] + [0]), 1)
        x["mae_flip"] = round(max([-(p - x["entry"]) * sg / ps for _, p in pth] + [0]), 1)
        x["mv_flip"] = round((pth[-1][1] - x["entry"]) * sg / ps, 1); x["flip_hours"] = round((pth[-1][0] - t0).total_seconds() / 3600, 1)
F["alerts"].sort(key=lambda a: a["hk"])
if now_note:
    F["meta"]["generated"] = (now_note).strftime("%Y-%m-%d %H:%M HK") + " (automatic update from the sheet log)"
    F["meta"]["window"] = F["alerts"][0]["hk"] + " to " + F["alerts"][-1]["hk"] + " HK"
    tag = " | AUTO: alerts from 30 Nov on come from the sheet log and are scored on M30 closes only (no highs or lows), so best and worst can be too small. 20 to 29 Nov has no data in the sheet. The findings below were written on 20 Nov and are not updated automatically."
    if "AUTO:" not in F["meta"]["verified"]: F["meta"]["verified"] += tag
json.dump(F, open(ff, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("fourh.json +%d" % n4)
# ---------- study_4h.json
sf = os.path.join(D, "study_4h.json")
S = json.load(open(sf, encoding="utf-8"))
def tkey(a): return (a["sym"], a["t"], a["dir"], a["tier"])
have = {tkey(a) for a in S["alerts"]}
def score(a, t0):
    R = abs(a["entry"] - a["sl"]); sg = 1 if a["dir"] == "buy" else -1; tR = abs(a["tp"] - a["entry"]) / R
    peak = 0.0; out = "open"; r = None; gb = None; gbk = "open"; now = 0.0
    for t, p in path_after(a["sym"], t0):
        rr = (p - a["entry"]) * sg / R; now = rr
        if out == "open":
            if rr <= -1: out = "stop"; r = -1.0
            elif rr >= tR: out = "target"; r = round(tR, 2)
        peak = max(peak, rr)
        if gb is None:
            if peak >= 1 and rr <= peak * 0.7: gb = round(peak * 0.7, 2); gbk = "exit"
            elif rr <= -1: gb = -1.0; gbk = "stop"
        if out != "open" and gb is not None: break
    return R, tR, peak, now, out, r, gb, gbk
n5 = 0
for a in fh:
    ts = fmt_t(a["t"]); tier = "T%d" % a["tier"]
    rec = dict(sym=a["sym"], t=ts, tier=tier, dir=a["dir"], lag=a["lag"], entry=a["entry"], tp=a["tp"], sl=a["sl"], src="log", tradable=True)
    if (rec["sym"], ts, rec["dir"], tier) in have: continue
    rec["out"] = "open"; rec["note"] = ""; rec["scored"] = True; S["alerts"].append(rec); n5 += 1
for a in S["alerts"]:
    if a.get("src") != "log" or a.get("out") not in ("open", None): continue
    cand = next((b for b in fh if b["sym"] == a["sym"] and fmt_t(b["t"]) == a["t"] and b["dir"] == a["dir"] and "T%d" % b["tier"] == a["tier"]), None)
    if not cand: continue
    R, tR, peak, now, out, r, gb, gbk = score(cand, cand["t"])
    sym = a["sym"]; ps = pipsize(sym, "study"); sg = 1 if a["dir"] == "buy" else -1
    a["out"] = out; a["peak"] = round(peak, 2); a["scored"] = R / ps >= 0 and abs(cand["tp"] - cand["entry"]) > 0
    note = "From the sheet log. Scored on M30 closes only (no highs or lows), so a touch between closes can be missed. Re-marked %s HK." % (now_note.strftime("%d %b %H:%M") if now_note else "")
    if cand["caution"]: note = "CAUTION counter-trend. " + note
    a["note"] = note
    if out == "open":
        a["now"] = round(now, 2); a["pips"] = round(now * R / ps, 1); a.pop("r", None); a.pop("gb30", None); a.pop("gb30k", None)
    else:
        a["r"] = r; a["pips"] = round(r * R / ps, 1); a["gb30"] = gb if gb is not None else r; a["gb30k"] = gbk if gb is not None else out; a.pop("now", None)
S["asof"] = (now_note.strftime("%d %b %Y %H:%M") + " HK (automatic update)") if now_note else S["asof"]
auto = "Alerts from 30 Nov on are added and re-marked automatically from the sheet log each night, scored on M30 closes only. The findings and method text on this tab were last written on 1 Dec and are not updated automatically."
S["gaps"] = [g for g in S["gaps"] if not g.startswith("Alerts from 30 Nov on")]; S["gaps"].insert(0, auto)
json.dump(S, open(sf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("study_4h.json +%d" % n5, "asof", S["asof"])
