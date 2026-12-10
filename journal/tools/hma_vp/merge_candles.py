#!/usr/bin/env python3
"""Merge new 30m candles into the stored cache so the nightly run only has to fetch recent bars.

Usage: merge_candles.py CACHE.json NEW.json
  CACHE.json  journal/data/candles_cache.json  {SYMBOL: {"t": [...], "h": [...], "l": [...]}}
  NEW.json    same shape, built from the TradingView ohlcv result (t = bar open, unix seconds)
Bars are keyed by t; a new bar replaces a stored bar with the same t. Nothing is ever deleted.
Each symbol's arrays must have equal lengths, or the script stops without writing.
"""
import json, sys
cache = json.load(open(sys.argv[1])); new = json.load(open(sys.argv[2]))
for sym, v in new.items():
    assert len(v["t"]) == len(v["h"]) == len(v["l"]), sym + ": array lengths differ"
    m = {t: (h, l) for t, h, l in zip(*(cache.get(sym, {}).get(k, []) for k in ("t", "h", "l")))}
    for t, h, l in zip(v["t"], v["h"], v["l"]): m[t] = (h, l)
    ts = sorted(m)
    cache[sym] = {"t": ts, "h": [m[t][0] for t in ts], "l": [m[t][1] for t in ts]}
    print(sym, len(ts), "bars, last t", ts[-1])
json.dump(cache, open(sys.argv[1], "w"))
