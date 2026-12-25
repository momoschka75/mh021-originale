#!/usr/bin/env python3
"""MH-02.1 - Zeitliche SOL/USD-Preisberechnung: alte (MH-02) und korrigierte Fassung.

Regeln M2 aus MH-02 bleiben unveraendert. Geaendert wird NUR die Auswahl des
SOL/USD-Minutenkurses:

  alt (MH-02): minute = floor(time_ms / 60000) * 60; Kurs = Schliesskurs DIESER Minute.
               Der Schlusskurs dieser Minute steht erst am Minutenende fest, also
               NACH dem Trade -> Zukunftsinformation.
  neu (MH-02.1, streng konservativ): Kurs = Schliesskurs der letzten VOLLSTAENDIG
               ABGESCHLOSSENEN Minute, die STRIKT VOR dem Trade abgeschlossen ist:
               Kerze m (Beginn m, Schluss m+60) ist zulaessig, wenn m + 60 < t.
               minute = floor((time_ms - 1) / 60000) * 60 - 60.
               Fuer t = 14:00:08 ist das die Minute 13:59 (Schluss um 14:00:00).
               Fuer t = 14:00:00.000 ist das die Minute 13:58 (13:59 schliesst erst
               genau zu diesem Zeitpunkt). Fuer t = 14:01:00.000 ebenfalls 13:59;
               erst t = 14:01:00.001 nutzt die Minute 14:00.
               Fehlt diese Kerze oder ist der Zeitstempel unklar -> NOT_VERIFIED,
               kein Schaetzwert, keine Ersatzrechnung.

Nur Standardbibliothek. Importiert keine Dateien aus dem Ordner mh02.
"""
from collections import Counter, defaultdict

THRESHOLD = 11.0
MODES = ("same_minute", "previous_closed")


def minute_of(time_ms):
    return (int(time_ms) // 1000 // 60) * 60


def rate_minute(mode, time_ms):
    if mode == "same_minute":
        return minute_of(time_ms)
    # Streng konservativ: Kerze muss abgeschlossen sein, BEVOR der Trade beginnt.
    # Kerze mit Beginn m endet bei m+60; zulaessig ist m+60 < t  <=>  m <= floor((t-1)/60000)*60 - 60.
    k = (int(time_ms) - 1) // 60000
    return k * 60 - 60


def valid_time(e):
    """Zeitstempel eindeutig: time ist ganze Millisekunde >= 0 und timestamp (Sekunde) passt dazu."""
    t = e.get("time")
    ts = e.get("timestamp")
    if not isinstance(t, int) or isinstance(t, bool) or t < 0:
        return False
    if not isinstance(ts, int) or isinstance(ts, bool):
        return False
    return ts == t // 1000


def _load(events):
    """Nur fuer Kompatibilitaet, falls Ereignisse als Liste uebergeben werden."""
    return events


def evaluate_mint(mint, events, rates, mode="same_minute", check_time=False):
    assert mode in MODES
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

    # R5: exakte Doppelzeilen zaehlen einmal und setzen NOT_VERIFIED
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

    # R: unklare Zeitstempel / nicht eindeutig zuordenbare Trades (nur korrigierte Fassung)
    if check_time:
        if any(not valid_time(t) for t in trades):
            reasons.append("zeitstempel_unklar")
        if any(not isinstance(t.get("signature"), str) or not t.get("signature").strip() for t in trades):
            reasons.append("trade_nicht_eindeutig")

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

    # R3: USD-Umrechnung der Zeitreihe ab erstem Buy mit dem gewaehlten Kursmodus
    points = []
    missing_rate = 0
    missing_time = 0
    if first_buy is not None:
        for t in cand:
            if t["_line"] < first_buy["_line"]:
                continue
            if t.get("price") is None or t.get("quote") not in ("SOL", "USD"):
                continue
            if t["quote"] == "SOL":
                if check_time and not valid_time(t):
                    missing_time += 1
                    continue
                r = rates.get(rate_minute(mode, t["time"]))
                if r is None:
                    missing_rate += 1
                    continue
                usd = t["price"] * r
            else:
                usd = t["price"]
            points.append((t["_line"], usd, t.get("venue"), t.get("action")))
    if missing_rate:
        reasons.append("sol_usd_kurs_fehlt" if mode == "same_minute" else "vorherige_kerze_fehlt")
    if check_time and missing_time:
        reasons.append("zeitstempel_unklar")

    first_price = max_price = multiple = None
    first_rate_minute = first_rate = None
    if points:
        usd0 = None
        if first_buy is not None:
            if first_buy["quote"] == "USD":
                usd0 = first_buy["price"]
            elif first_buy["quote"] == "SOL":
                if not (check_time and not valid_time(first_buy)):
                    rm = rate_minute(mode, first_buy["time"])
                    r0 = rates.get(rm)
                    if r0 is not None:
                        usd0 = first_buy["price"] * r0
                        first_rate_minute = rm
                        first_rate = r0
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
        "first_rate_minute": first_rate_minute,
        "first_rate": first_rate,
        "priced_points_from_first_buy": len(points),
    }


def evaluate(events, rates, mode="same_minute", check_time=False):
    seen = []
    for e in events:
        m = e.get("mint")
        if m and m not in seen:
            seen.append(m)
    rows = [evaluate_mint(m, events, rates, mode=mode, check_time=check_time) for m in seen]
    rows.sort(key=lambda r: (not r["hit_candidate"], -(r["ath_multiple_usd"] or 0), -r["trades"], r["mint"]))
    reason_counts = Counter()
    for r in rows:
        for x in r["reasons"]:
            reason_counts[x] += 1
    summary = {
        "threshold": THRESHOLD,
        "mints": len(rows),
        "status_counts": dict(Counter(r["status"] for r in rows)),
        "reason_counts": dict(reason_counts),
        "verified_hits": [r["mint"] for r in rows if r["status"] == "HIT"],
        "hit_candidates": [r["mint"] for r in rows if r["hit_candidate"]],
        "verified_multiple_max": max((r["ath_multiple_usd"] for r in rows if r["status"] in ("HIT", "NO_HIT")), default=None),
        "candidate_multiple_max": max((r["ath_multiple_usd"] for r in rows if r["ath_multiple_usd"] is not None), default=None),
    }
    return rows, summary
