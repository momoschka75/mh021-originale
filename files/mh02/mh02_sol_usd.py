#!/usr/bin/env python3
"""MH-02: SOL/USD-Kurstabelle aus bereits geladenen Boersenkerzen bauen (kein Netz, keine Installation).

Quellen: Coinbase Exchange SOL-USD (1-Minuten-Kerzen, Schliesskurs) als Primaerquelle,
OKX SOL-USDT (1-Minuten-Kerzen) als Gegenprobe.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CB_FILE = os.path.join(HERE, "coinbase-solusd-1m.json")
OKX_FILE = os.path.join(HERE, "okx-solusdt-1m.json")
OUT = os.path.join(HERE, "sol-usd-kurse.json")


def build():
    cb = json.load(open(CB_FILE, encoding="utf-8"))
    # Coinbase: [time, low, high, open, close, volume]
    cb_map = {int(c[0]): float(c[4]) for c in cb}
    okx = json.load(open(OKX_FILE, encoding="utf-8"))
    okx_map = {}
    if okx.get("code") == "0":
        # OKX: [ts_ms, open, high, low, close, ...]
        okx_map = {int(x[0]) // 1000: float(x[4]) for x in okx.get("data", [])}
    only_cb = sorted(set(cb_map) - set(okx_map))
    only_okx = sorted(set(okx_map) - set(cb_map))
    both = sorted(set(cb_map) & set(okx_map))
    diffs = []
    for m in both:
        a, b = cb_map[m], okx_map[m]
        diffs.append({"minute": m, "coinbase_close": a, "okx_close": b,
                      "abs_diff": round(abs(a - b), 4),
                      "rel_pct": round(abs(a - b) / a * 100.0, 4)})
    max_rel = max((d["rel_pct"] for d in diffs), default=None)
    out = {
        "unit": "USD pro 1 SOL, Schliesskurs der Minute (UTC)",
        "lookup": "minute = floor(time_ms / 1000 / 60) * 60",
        "primary": "Coinbase Exchange SOL-USD, 1m Schliesskurs",
        "crosscheck": "OKX SOL-USDT, 1m Schliesskurs",
        "candles": {str(k): cb_map[k] for k in sorted(cb_map)},
        "okx_candles": {str(k): okx_map[k] for k in sorted(okx_map)},
        "crosscheck_rows": diffs,
        "crosscheck_max_rel_pct": max_rel,
        "only_coinbase_minutes": only_cb,
        "only_okx_minutes": only_okx,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps({"candles": len(cb_map), "okx": len(okx_map), "both": len(both),
                      "max_rel_pct": max_rel, "sample_minute_1796997600": cb_map.get(1796997600),
                      "okx_1796997600": okx_map.get(1796997600)}, ensure_ascii=False))


if __name__ == "__main__":
    build()
