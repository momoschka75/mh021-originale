#!/usr/bin/env python3
"""MH-02: Auswertungslogik M2 (korrigiert) und M1 (alt, MH-01) fuer Shrine-Trades.

Nur Standardbibliothek. Regeln M2:
 R1 Reihenfolge: Dateireihenfolge = Kettenreihenfolge. Bloecke muessen nicht-fallend sein.
 R2 Erster Preis: erster BUY mit Preis nach CREATE (nicht der erste Verkauf, nicht der erste Trade).
    Fehlt CREATE im Datensatz oder liegt vor dem ersten Buy ein anderer Trade, ist der Start unsicher.
 R3 USD: price * SOL/USD-Kurs der Minute bei quote=SOL; price direkt bei quote=USD.
    quote=token oder fehlender Kurs => nicht in USD umrechenbar.
 R4 Fehlende Preise (price null) => NOT_VERIFIED, nie Verlierer.
 R5 Doppelte Zeilen (gleiche Signatur, Mint, Trader, Aktion, Zeit, Rohmengen, Preis) zaehlen einmal
    und machen den Coin NOT_VERIFIED. Mehrere Zeilen einer Signatur mit verschiedenen Mints/Tradern sind gueltig.
 R6 Curve und Pool werden in einer Zeitreihe zusammengefuehrt. Pool-Trade vor MIGRATE oder
    Curve-Trade nach MIGRATE oder fehlendes MIGRATE beim Venue-Wechsel => Widerspruch.
 R7 Status: HIT (geprueft, >=11x USD), NO_HIT (geprueft, <11x), NOT_VERIFIED (mindestens ein Grund).
    hit_candidate = >=11x, auch wenn NOT_VERIFIED (wird getrennt untersucht).
"""
import json
import os
import sys
from collections import Counter, defaultdict

THRESHOLD = 11.0
HERE = os.path.dirname(os.path.abspath(__file__))


def load_events(path):
    events = []
    with open(path, "r", encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            e = json.loads(line)
            e["_line"] = ln
            events.append(e)
    return events


def load_rates(path):
    d = json.load(open(path, encoding="utf-8"))
    return {int(k): v for k, v in d["candles"].items()}, d


def minute_of(time_ms):
    return (int(time_ms) // 1000 // 60) * 60


def order_checks(events):
    blocks = [e["block"] for e in events if isinstance(e.get("block"), int)]
    return {
        "block_non_decreasing": all(blocks[i] <= blocks[i + 1] for i in range(len(blocks) - 1)),
        "blocks": len(blocks),
        "txIndex_present_trades": sum(1 for e in events
                                      if e.get("action") in ("buy", "sell") and e.get("txIndex") is not None),
        "txIndex_null_trades": sum(1 for e in events
                                   if e.get("action") in ("buy", "sell") and e.get("txIndex") is None),
    }


def method_m1(events):
    """Alte Methode MH-01: erster Trade mit Preis (auch Sell), Quoten gemischt, keine Status."""
    per = defaultdict(list)
    for e in events:
        if e.get("action") in ("buy", "sell") and e.get("mint"):
            per[e["mint"]].append(e)
    out = {}
    for mint, tr in per.items():
        priced = [t for t in tr if t.get("price") is not None]
        first = priced[0] if priced else None
        mx = max((t["price"] for t in priced), default=None)
        mult = (mx / first["price"]) if first and mx is not None and first["price"] else None
        out[mint] = {
            "trades": len(tr), "priced_trades": len(priced),
            "first_price": first["price"] if first else None,
            "first_quote": first.get("quote") if first else None,
            "first_action": first.get("action") if first else None,
            "max_price": mx, "multiple": mult,
            "hit_11x": bool(mult is not None and mult >= THRESHOLD),
        }
    return out


def evaluate_mint(mint, events, rates):
    evs = [e for e in events if e.get("mint") == mint]
    creates = [e for e in evs if e.get("action") == "create"]
    migrates = [e for e in evs if e.get("action") == "migrate"]
    trades = [e for e in evs if e.get("action") in ("buy", "sell")]
    reasons, notes = [], []

    create = creates[0] if creates else None
    if len(creates) > 1:
        reasons.append("mehrere_create")
    if create is None:
        reasons.append("kein_create_im_datensatz")

    # R5: exakte Doppelzeilen
    seen = set()
    uniq = []
    dups = 0
    for t in trades:
        k = (t.get("signature"), mint, t.get("trader"), t.get("action"), t.get("time"),
             t.get("tokenAmountRaw"), t.get("solAmount"), t.get("quoteAmount"), t.get("price"))
        if k in seen:
            dups += 1
            continue
        seen.add(k)
        uniq.append(t)
    if dups:
        reasons.append("doppelte_zeile")
    trades = uniq

    if create is not None and any(t["_line"] < create["_line"] for t in trades):
        reasons.append("trade_vor_create")

    has_curve = any(t.get("venue") == "curve" for t in trades)
    has_pool = any(t.get("venue") == "pool" for t in trades)
    mig = migrates[0] if migrates else None
    if len(migrates) > 1:
        reasons.append("mehrere_migrate")
    if has_curve and has_pool:
        if mig is None:
            reasons.append("migrate_fehlt_bei_venuewechsel")
        else:
            if any(t.get("venue") == "pool" and t["_line"] < mig["_line"] for t in trades):
                reasons.append("pool_vor_migrate")
            if any(t.get("venue") == "curve" and t["_line"] > mig["_line"] for t in trades):
                reasons.append("curve_nach_migrate")
    if has_pool and not has_curve and mig is not None:
        notes.append("pool_only_mit_migrate")

    # R4: fehlende Preise
    missing_price = sum(1 for t in trades if t.get("price") is None)
    if missing_price:
        reasons.append("fehlender_preis")
    if any(t.get("quoteAmount") is None and t.get("price") is not None for t in trades):
        reasons.append("preis_ohne_quoteAmount")

    # R3: Quote-Waehrungen
    quotes = sorted({str(t.get("quote")) for t in trades})
    if any(t.get("quote") not in ("SOL", "USD") for t in trades):
        reasons.append("quote_nicht_in_usd")

    cand = [t for t in trades if create is None or t["_line"] > create["_line"]]
    first_buy = None
    for t in cand:
        if t.get("action") == "buy" and t.get("price") is not None and t.get("quote") in ("SOL", "USD"):
            first_buy = t
            break
    if first_buy is None:
        reasons.append("kein_buy_mit_preis_nach_create")
    else:
        earlier = [t for t in cand if t["_line"] < first_buy["_line"]]
        if earlier:
            al = Counter(t.get("action") for t in earlier)
            if al.get("sell"):
                reasons.append("sell_vor_erstem_buy")
            if al.get("buy") and any(t.get("price") is None for t in earlier if t.get("action") == "buy"):
                notes.append("unbepreister_buy_vor_erstem_buy")
            if any(t.get("price") is not None for t in earlier):
                reasons.append("bepreister_trade_vor_erstem_buy")

    # R3: USD-Umrechnung der Zeitreihe ab erstem Buy
    points = []
    rate_missing = 0
    if first_buy is not None:
        for t in cand:
            if t["_line"] < first_buy["_line"]:
                continue
            if t.get("price") is None or t.get("quote") not in ("SOL", "USD"):
                continue
            if t["quote"] == "SOL":
                r = rates.get(minute_of(t["time"]))
                if r is None:
                    rate_missing += 1
                    continue
                usd = t["price"] * r
            else:
                usd = t["price"]
            points.append((t["_line"], usd, t.get("venue"), t.get("action")))
    if rate_missing:
        reasons.append("sol_usd_kurs_fehlt")

    first_price = max_price = multiple = None
    if points:
        usd0 = (first_buy["price"] * rates[minute_of(first_buy["time"])]
                if first_buy["quote"] == "SOL" and minute_of(first_buy["time"]) in rates
                else (first_buy["price"] if first_buy["quote"] == "USD" else None))
        if usd0 is not None:
            first_price = usd0
            max_price = max(p[1] for p in points)
            multiple = max_price / first_price if first_price > 0 else None

    status = "NOT_VERIFIED" if reasons else ("HIT" if (multiple is not None and multiple >= THRESHOLD) else "NO_HIT")
    hit_candidate = bool(multiple is not None and multiple >= THRESHOLD)
    return {
        "mint": mint,
        "status": status,
        "reasons": sorted(set(reasons)),
        "notes": notes,
        "hit_candidate": hit_candidate,
        "trades": len(trades),
        "duplicate_rows": dups,
        "missing_price_trades": missing_price,
        "quotes": quotes,
        "venues": {"curve": sum(1 for t in trades if t.get("venue") == "curve"),
                   "pool": sum(1 for t in trades if t.get("venue") == "pool")},
        "has_create": create is not None,
        "has_migrate": mig is not None,
        "first_buy_line": first_buy["_line"] if first_buy else None,
        "first_buy_action": first_buy.get("action") if first_buy else None,
        "first_buy_quote": first_buy.get("quote") if first_buy else None,
        "first_buy_venue": first_buy.get("venue") if first_buy else None,
        "first_usd_price": first_price,
        "max_usd_price": max_price,
        "ath_multiple_usd": multiple,
        "priced_points_from_first_buy": len(points),
    }


def evaluate(events, rates):
    mints = []
    seen = []
    for e in events:
        m = e.get("mint")
        if m and m not in seen:
            seen.append(m)
    m2 = {}
    for mint in seen:
        m2[mint] = evaluate_mint(mint, events, rates)
    mints = [m2[m] for m in seen]
    # Sortierung: erst Kandidaten, dann Multiple absteigend
    mints.sort(key=lambda r: (not r["hit_candidate"], -(r["ath_multiple_usd"] or 0), -r["trades"], r["mint"]))
    status_counts = Counter(r["status"] for r in mints)
    reason_counts = Counter()
    for r in mints:
        for x in r["reasons"]:
            reason_counts[x] += 1
    summary = {
        "threshold": THRESHOLD,
        "mints": len(mints),
        "status_counts": dict(status_counts),
        "reason_counts": dict(reason_counts),
        "verified_hits": [r["mint"] for r in mints if r["status"] == "HIT"],
        "hit_candidates": [r["mint"] for r in mints if r["hit_candidate"]],
        "verified_multiple_max": max((r["ath_multiple_usd"] for r in mints
                                      if r["status"] in ("HIT", "NO_HIT")), default=None),
        "candidate_multiple_max": max((r["ath_multiple_usd"] for r in mints
                                       if r["ath_multiple_usd"] is not None), default=None),
    }
    return mints, summary


def compare(events, rates, rates_doc):
    m1 = method_m1(events)
    mints, summary = evaluate(events, rates)
    m2 = {r["mint"]: r for r in mints}
    checks = order_checks(events)

    old_hits = [m for m, r in m1.items() if r["hit_11x"]]
    old_first_sell = [m for m, r in m1.items() if r["first_action"] == "sell"]
    old_first_sell_priced = [m for m, r in m1.items() if r["first_action"] == "sell" and r["first_price"] is not None]
    changed_first = []
    changed_mult = []
    for m, r in m1.items():
        n = m2[m]
        if r["first_price"] is not None and n["first_usd_price"] is not None:
            # Vergleich nur bei gleicher Waehrung (SOL/ SOL) oder USD direkt; Quotenmix wird getrennt gezaehlt
            if r["first_quote"] == n["first_buy_quote"]:
                if abs(r["first_price"] - n["first_usd_price"]) > 1e-18 * max(1.0, abs(r["first_price"])):
                    changed_first.append(m)
                if r["multiple"] is not None and n["ath_multiple_usd"] is not None:
                    if abs(r["multiple"] - n["ath_multiple_usd"]) > 1e-9 * max(1.0, abs(r["multiple"])):
                        changed_mult.append({"mint": m, "old_multiple": r["multiple"],
                                             "new_multiple": n["ath_multiple_usd"],
                                             "reasons": n["reasons"]})
    changed_mult.sort(key=lambda x: -abs(x["new_multiple"] - x["old_multiple"]))
    out = {
        "order_checks": checks,
        "old": {
            "mints": len(m1),
            "mints_with_price": sum(1 for r in m1.values() if r["first_price"] is not None),
            "hits_11x": len(old_hits), "hit_mints": old_hits,
            "first_priced_trade_is_sell": len(old_first_sell_priced),
            "mints_first_trade_is_sell_any": len(old_first_sell),
            "multi_quote_mints": sum(1 for m, r in m1.items()
                                     if len({t.get("quote") for t in events
                                             if t.get("mint") == m and t.get("action") in ("buy", "sell")}) > 1),
            "missing_price_treated_as_no_hit": True,
        },
        "new": summary,
        "differences": {
            "old_hit_mints": old_hits,
            "new_verified_hit_mints": summary["verified_hits"],
            "new_hit_candidate_mints": summary["hit_candidates"],
            "mints_where_first_price_changed_same_quote": len(changed_first),
            "mints_where_multiple_changed_same_quote": len(changed_mult),
            "largest_multiple_changes": changed_mult[:10],
        },
        "rates": {"crosscheck_max_rel_pct": rates_doc.get("crosscheck_max_rel_pct"),
                  "minutes": len(rates)},
    }
    return out, mints


def main():
    sample = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "solana-sample.jsonl")
    rates_file = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "sol-usd-kurse.json")
    out_json = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "mh02-ergebnis.json")
    out_csv = sys.argv[4] if len(sys.argv) > 4 else os.path.join(HERE, "mh02-mints.csv")
    events = load_events(sample)
    rates, rates_doc = load_rates(rates_file)
    diff, mints = compare(events, rates, rates_doc)
    res = {"sample": sample, "rates_file": rates_file, "comparison": diff, "per_mint": mints}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    cols = ["mint", "status", "hit_candidate", "trades", "duplicate_rows", "missing_price_trades",
            "quotes", "venues", "has_create", "has_migrate", "first_buy_action", "first_buy_quote",
            "first_buy_venue", "first_usd_price", "max_usd_price", "ath_multiple_usd", "reasons"]
    with open(out_csv, "w", encoding="utf-8") as f:
        f.write(",".join(cols) + "\n")
        for r in mints:
            row = []
            for c in cols:
                v = r[c]
                if isinstance(v, list):
                    v = "|".join(v)
                elif isinstance(v, dict):
                    v = "curve={curve};pool={pool}".format(**v)
                elif v is None:
                    v = ""
                elif isinstance(v, bool):
                    v = "ja" if v else "nein"
                row.append('"' + str(v).replace('"', "'") + '"' if isinstance(v, str) and ("," in v or ";" in v) else str(v))
            f.write(",".join(row) + "\n")
    print(json.dumps({"comparison": diff, "statuses": Counter(r["status"] for r in mints)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
