#!/usr/bin/env python3
"""MH-02.1 - Lauf auf dem kostenlosen Datensatz aus MH-02.

Liest (nur lesend): files/mh02/solana-sample.jsonl, files/mh02/sol-usd-kurse.json,
files/mh02/mh02-ergebnis.json. Schreibt nur in files/mh-02-1/:
  ergebnis.json, vergleich.csv, raw/lauf.txt.

alt = MH-02-Verhalten (Schlusskurs derselben Minute)
neu = korrigiertes Verhalten (letzte vollstaendig abgeschlossene Minute vor dem Trade)
"""
import csv
import json
import math
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)                    # files/mh-02-1
FILES = os.path.dirname(PROJ)                   # files
ORIG = os.path.join(FILES, "mh02")

import mh021_auswertung as A  # noqa: E402


def iso(sec):
    return datetime.fromtimestamp(int(sec), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_events():
    events = []
    with open(os.path.join(ORIG, "solana-sample.jsonl"), encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if line:
                e = json.loads(line)
                e["_line"] = ln
                events.append(e)
    return events


def main():
    os.makedirs(os.path.join(PROJ, "raw"), exist_ok=True)
    erstellt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    events = load_events()
    with open(os.path.join(ORIG, "sol-usd-kurse.json"), encoding="utf-8") as f:
        rates_doc = json.load(f)
    rates = {int(k): float(v) for k, v in rates_doc["candles"].items()}
    with open(os.path.join(ORIG, "mh02-ergebnis.json"), encoding="utf-8") as f:
        published = json.load(f)

    old_rows, old_sum = A.evaluate(events, rates, mode="same_minute", check_time=False)
    new_rows, new_sum = A.evaluate(events, rates, mode="previous_closed", check_time=True)
    old = {r["mint"]: r for r in old_rows}
    new = {r["mint"]: r for r in new_rows}

    # 1) Replikation der veroeffentlichten MH-02-Ergebnisse mit der alten Fassung
    pub = {r["mint"]: r for r in published["per_mint"]}
    fields = ["status", "reasons", "hit_candidate", "trades", "duplicate_rows", "missing_price_trades",
              "quotes", "venues", "has_create", "has_migrate", "first_buy_line", "first_buy_action",
              "first_buy_quote", "first_buy_venue", "first_usd_price", "max_usd_price",
              "ath_multiple_usd", "priced_points_from_first_buy"]
    repl_mismatch = 0
    repl_fields = 0
    for m, p in pub.items():
        g = old.get(m)
        if g is None:
            repl_mismatch += 1
            continue
        for f in fields:
            a, b = g.get(f), p.get(f)
            if isinstance(a, float) or isinstance(b, float):
                same = (a is not None and b is not None and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-18))
            else:
                same = (a == b)
            if not same:
                repl_mismatch += 1
            repl_fields += 1

    # 2) Vergleich alt/neu je Mint
    vrows = []
    counts = Counter()
    for m in sorted(old):
        o, n = old[m], new[m]
        def samef(a, b):
            if a is None and b is None:
                return True
            if a is None or b is None:
                return False
            return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-18)
        status_gleich = o["status"] == n["status"]
        reasons_gleich = o["reasons"] == n["reasons"]
        cand_gleich = o["hit_candidate"] == n["hit_candidate"]
        first_gleich = samef(o["first_usd_price"], n["first_usd_price"])
        max_gleich = samef(o["max_usd_price"], n["max_usd_price"])
        mult_gleich = samef(o["ath_multiple_usd"], n["ath_multiple_usd"])
        kurs_gleich = o["first_rate_minute"] == n["first_rate_minute"] and samef(o["first_rate"], n["first_rate"])
        betroffen = not (status_gleich and reasons_gleich and cand_gleich and first_gleich and max_gleich and mult_gleich)
        if not status_gleich:
            counts["status_geaendert"] += 1
        if not reasons_gleich:
            counts["reasons_geaendert"] += 1
        if not cand_gleich:
            counts["hit_candidate_geaendert"] += 1
        if not first_gleich:
            counts["first_usd_geaendert"] += 1
        if not max_gleich:
            counts["max_usd_geaendert"] += 1
        if not mult_gleich:
            counts["multiple_geaendert"] += 1
        if not kurs_gleich:
            counts["kursminute_geaendert"] += 1
        if betroffen:
            counts["betroffene_mints"] += 1
            if o["first_buy_quote"] == "SOL":
                counts["betroffen_erster_buy_SOL"] += 1
            elif o["first_buy_quote"] == "USD":
                counts["betroffen_erster_buy_USD"] += 1
            else:
                counts["betroffen_ohne_ersten_buy"] += 1
        else:
            counts["nicht_betroffen"] += 1
        vrows.append({
            "mint": m, "betroffen": "ja" if betroffen else "nein",
            "erster_buy_quote": o["first_buy_quote"] or "",
            "alt_status": o["status"], "neu_status": n["status"], "status_gleich": "ja" if status_gleich else "nein",
            "alt_reasons": "|".join(o["reasons"]), "neu_reasons": "|".join(n["reasons"]),
            "alt_first_usd": o["first_usd_price"], "neu_first_usd": n["first_usd_price"],
            "first_usd_gleich": "ja" if first_gleich else "nein",
            "alt_max_usd": o["max_usd_price"], "neu_max_usd": n["max_usd_price"],
            "max_usd_gleich": "ja" if max_gleich else "nein",
            "alt_multiple": o["ath_multiple_usd"], "neu_multiple": n["ath_multiple_usd"],
            "multiple_gleich": "ja" if mult_gleich else "nein",
            "alt_kurs_minute_utc": iso(o["first_rate_minute"]) if o["first_rate_minute"] else "",
            "neu_kurs_minute_utc": iso(n["first_rate_minute"]) if n["first_rate_minute"] else "",
            "alt_kurs": o["first_rate"], "neu_kurs": n["first_rate"],
        })
    vrows.sort(key=lambda r: (r["betroffen"] != "ja", r["mint"]))
    with open(os.path.join(PROJ, "vergleich.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(vrows[0].keys()))
        w.writeheader()
        for r in vrows:
            w.writerow(r)

    # 3) Grenzfaelle auf den echten Daten
    trades = [e for e in events if e.get("action") in ("buy", "sell")]
    minutes = Counter((e["time"] // 60000) * 60 for e in trades if isinstance(e.get("time"), int))
    sol_trades = [e for e in trades if e.get("quote") == "SOL"]
    edge = {
        "trades_gesamt": len(trades),
        "trades_in_minute_14_00_utc": minutes.get(1796997600, 0),
        "trades_minuten_verteilung": {iso(k): v for k, v in sorted(minutes.items())},
        "trades_am_minutenanfang": sum(1 for e in trades if e["time"] % 60000 == 0),
        "trades_innerhalb_minute": sum(1 for e in trades if e["time"] % 60000 != 0),
        "trades_am_minutenwechsel": sum(1 for e in trades if e["time"] % 60000 == 0 and e["time"] > min(trades, key=lambda x: x["time"])["time"]),
        "trades_exakt_am_minutenanfang": sum(1 for e in trades if e["time"] % 60000 == 0),
        "trades_deren_kerze_erst_am_trade_ende": sum(1 for e in trades if (A.rate_minute("previous_closed", e["time"]) + 60) * 1000 == e["time"]),
        "mehrere_trades_in_derselben_minute_mints": sum(1 for m in old if sum(1 for e in trades if e.get("mint") == m) > 1),
        "trades_SOL_gesamt": len(sol_trades),
        "trades_SOL_alter_kurs_minute_gleich_trade_minute": sum(1 for e in sol_trades if A.minute_of(e["time"]) == A.rate_minute("same_minute", e["time"])),
        "trades_SOL_neuer_kurs_minute_vor_trade": sum(1 for e in sol_trades if A.rate_minute("previous_closed", e["time"]) == A.minute_of(e["time"]) - 60),
        "trades_ohne_vorherige_kerze": 0,
        "mints_mit_vorherige_kerze_fehlt": new_sum["reason_counts"].get("vorherige_kerze_fehlt", 0),
        "mints_mit_zeitstempel_unklar": new_sum["reason_counts"].get("zeitstempel_unklar", 0),
        "mints_mit_trade_nicht_eindeutig": new_sum["reason_counts"].get("trade_nicht_eindeutig", 0),
        "datenzeitraum_utc": {"von": iso(min(e["time"] for e in trades) // 1000), "bis": iso(max(e["time"] for e in trades) // 1000)},
    }
    # Vorherige Kerze fuer jede Handelsminute vorhanden?
    missing_prev = sorted({A.rate_minute("previous_closed", e["time"]) for e in trades if A.rate_minute("previous_closed", e["time"]) not in rates})
    edge["trades_ohne_vorherige_kerze"] = sum(1 for e in trades if A.rate_minute("previous_closed", e["time"]) not in rates)

    # 4) Testzusammenfassung aus tests/testergebnis.txt
    tp = os.path.join(PROJ, "tests", "testergebnis.txt")
    tests = {"datei": "tests/testergebnis.txt", "ausgefuehrt": False}
    if os.path.isfile(tp):
        txt = open(tp, encoding="utf-8", errors="replace").read()
        m = re.search(r"Ran (\d+) tests?", txt)
        tests = {"datei": "tests/testergebnis.txt", "ausgefuehrt": True,
                 "anzahl": int(m.group(1)) if m else None,
                 "status": "OK" if re.search(r"^OK\s*$", txt, re.M) else "FEHLER"}

    rate_old = rates.get(1796997600)
    rate_new = rates.get(1796997540)
    ergebnis = {
        "projekt": "MH-02.1",
        "titel": "Kompaktpruefung der zeitlichen Preisberechnung (SOL/USD)",
        "erstellt_utc": erstellt,
        "auftrag": "Korrigieren, dass fuer einen Trade nicht der Schlusskurs derselben Minute (Zukunftsinformation) verwendet wird; stattdessen letzte vollstaendig abgeschlossene Minute davor. Fehlende Kerzen, unklare Zeitstempel, nicht eindeutige Trades => NOT_VERIFIED.",
        "datenbasis": {
            "trades_datei": "files/mh02/solana-sample.jsonl",
            "trades_datei_geaendert": False,
            "kurse_datei": "files/mh02/sol-usd-kurse.json",
            "kurse_datei_geaendert": False,
            "altergebnis_datei": "files/mh02/mh02-ergebnis.json",
            "events": len(events),
            "trades": len(trades),
            "mints": len(old),
            "kerzen": len(rates),
            "kerzen_primary": rates_doc.get("primary"),
            "kerzen_gegenprobe": rates_doc.get("crosscheck"),
            "gegenprobe_max_rel_pct": rates_doc.get("crosscheck_max_rel_pct"),
            "kurs_alt_14_00": rate_old,
            "kurs_neu_13_59": rate_new,
            "kurs_aenderung_prozent": round((rate_new / rate_old - 1.0) * 100.0, 4) if rate_old else None,
        },
        "befund": {
            "alte_regel": "Kurs = Schliesskurs der Minute floor(time/60000)*60 (also der laufenden Minute).",
            "problem": "Der Schliesskurs der laufenden Minute ist erst am Ende dieser Minute bekannt. Fuer einen Trade bei 14:00:08 ist er Zukunftsinformation.",
            "neue_regel": "Kurs = Schliesskurs der letzten vollstaendig abgeschlossenen Minute, die STRIKT vor dem Trade abgeschlossen ist: candle_minute + 60 < trade_time; minute = floor((time_ms-1)/60000)*60 - 60.",
            "begruendung_grenze": "Streng konservativ: 14:00:00.000 nutzt 13:58 (13:59 endet genau jetzt); 14:00:00.001 bis 14:01:00.000 nutzen 13:59; erst 14:01:00.001 nutzt 14:00.",
            "keine_schaetzung": "Fehlt die vorherige Kerze, ist der Zeitstempel unklar oder der Trade nicht eindeutig, wird NOT_VERIFIED gesetzt; Punkte ohne Kurs werden nicht geschaetzt.",
        },
        "replikation_mh02": {
            "mints_verglichen": len(pub),
            "felder_verglichen": repl_fields,
            "abweichungen": repl_mismatch,
            "status": "OK" if (repl_mismatch == 0 and len(pub) == 424) else "FEHLER",
        },
        "alt": {
            "status_counts": old_sum["status_counts"],
            "verified_hits": old_sum["verified_hits"],
            "hit_candidates": old_sum["hit_candidates"],
            "verified_multiple_max": old_sum["verified_multiple_max"],
            "candidate_multiple_max": old_sum["candidate_multiple_max"],
            "reason_counts": old_sum["reason_counts"],
        },
        "neu": {
            "status_counts": new_sum["status_counts"],
            "verified_hits": new_sum["verified_hits"],
            "hit_candidates": new_sum["hit_candidates"],
            "verified_multiple_max": new_sum["verified_multiple_max"],
            "candidate_multiple_max": new_sum["candidate_multiple_max"],
            "reason_counts": new_sum["reason_counts"],
        },
        "aenderungen": {
            "status_geaendert": counts["status_geaendert"],
            "reasons_geaendert": counts["reasons_geaendert"],
            "hit_candidate_geaendert": counts["hit_candidate_geaendert"],
            "first_usd_geaendert": counts["first_usd_geaendert"],
            "max_usd_geaendert": counts["max_usd_geaendert"],
            "multiple_geaendert": counts["multiple_geaendert"],
            "kursminute_geaendert": counts["kursminute_geaendert"],
            "betroffene_mints": counts["betroffene_mints"],
            "nicht_betroffen": counts["nicht_betroffen"],
            "davon_betroffen": {
                "erster_buy_SOL": counts["betroffen_erster_buy_SOL"],
                "erster_buy_USD": counts["betroffen_erster_buy_USD"],
                "ohne_ersten_buy": counts["betroffen_ohne_ersten_buy"],
            },
            "status_wechsel_liste": sorted(m for m in old if old[m]["status"] != new[m]["status"]),
            "gewinnertypen": {
                "bestaetigte_gewinner_alt": len(old_sum["verified_hits"]),
                "bestaetigte_gewinner_neu": len(new_sum["verified_hits"]),
                "NO_HIT_alt": old_sum["status_counts"].get("NO_HIT", 0),
                "NO_HIT_neu": new_sum["status_counts"].get("NO_HIT", 0),
                "NOT_VERIFIED_alt": old_sum["status_counts"].get("NOT_VERIFIED", 0),
                "NOT_VERIFIED_neu": new_sum["status_counts"].get("NOT_VERIFIED", 0),
                "hit_candidates_alt": len(old_sum["hit_candidates"]),
                "hit_candidates_neu": len(new_sum["hit_candidates"]),
            },
        },
        "grenzfaelle_echtdaten": edge,
        "tests": tests,
        "grenzen": [
            "Kostenloser Beispieldatensatz: 3.000 Trades, 424 Mints, 18 Sekunden am 2026-12-11 ab 14:00 UTC. Er zeigt Regeln, nicht die Gewinner.",
            "SOL/USD sind Boersenkurse (Coinbase SOL-USD, Gegenprobe OKX SOL-USDT, max. 0,088 % Abweichung), keine On-Chain-Kurse.",
            "Alle Trades liegen in derselben Minute 14:00 UTC, keiner genau auf einer Minutengrenze (fruehester 14:00:00.019). Deshalb aendert die Korrektur hier nur USD-Betraege, keine Multipes und keine Status. Dass Multiples sich aendern koennen, zeigen nur synthetische Tests (z. B. Test 10/11).",
            "Felder price=null, Token-Quote, fehlende create/migrate fuehren wie in MH-02 zu NOT_VERIFIED; daran aendert die Korrektur nichts.",
            "Es wurde nichts auf einem Server und nichts an MH-01-, MH-02- oder MH-FREE-Dateien geaendert.",
        ],
    }
    with open(os.path.join(PROJ, "ergebnis.json"), "w", encoding="utf-8") as f:
        json.dump(ergebnis, f, ensure_ascii=False, indent=1)

    L = []
    A_ = L.append
    A_("MH-02.1 - Lauf auf dem kostenlosen Datensatz aus MH-02")
    A_(f"Zeit (UTC): {erstellt}")
    A_("alt = Schlusskurs derselben Minute (MH-02); neu = letzte abgeschlossene Minute vor dem Trade")
    A_("")
    A_(f"Datenbasis: {len(events)} Events, {len(trades)} Trades, {len(old)} Mints, {len(rates)} Kerzen (Coinbase SOL-USD 1m)")
    A_(f"Handelszeitraum: {edge['datenzeitraum_utc']['von']} bis {edge['datenzeitraum_utc']['bis']}; alle Trades in Minute 14:00 UTC: {edge['trades_in_minute_14_00_utc']}")
    A_(f"Kurs alt (14:00): {rate_old}; Kurs neu (13:59): {rate_new}; Aenderung: {ergebnis['datenbasis']['kurs_aenderung_prozent']} %")
    A_("")
    A_(f"Replikation MH-02 mit alter Fassung: {len(pub)} Mints, {repl_fields} Felder verglichen, Abweichungen: {repl_mismatch} -> {ergebnis['replikation_mh02']['status']}")
    A_("")
    A_("Status alt/neu:")
    A_(f"  alt: {json.dumps(old_sum['status_counts'], ensure_ascii=False)}; HIT: {len(old_sum['verified_hits'])}; Kandidaten: {len(old_sum['hit_candidates'])}")
    A_(f"  neu: {json.dumps(new_sum['status_counts'], ensure_ascii=False)}; HIT: {len(new_sum['verified_hits'])}; Kandidaten: {len(new_sum['hit_candidates'])}")
    A_(f"  verified_multiple_max alt/neu: {old_sum['verified_multiple_max']} / {new_sum['verified_multiple_max']}")
    A_(f"  candidate_multiple_max alt/neu: {old_sum['candidate_multiple_max']} / {new_sum['candidate_multiple_max']}")
    A_("")
    A_("Aenderungen:")
    for k in ("status_geaendert", "reasons_geaendert", "hit_candidate_geaendert", "first_usd_geaendert",
              "max_usd_geaendert", "multiple_geaendert", "kursminute_geaendert", "betroffene_mints", "nicht_betroffen"):
        A_(f"  {k}: {counts[k]}")
    A_(f"  betroffene Mints nach erstem Buy: SOL={counts['betroffen_erster_buy_SOL']}, USD={counts['betroffen_erster_buy_USD']}, ohne ersten Buy={counts['betroffen_ohne_ersten_buy']}")
    A_("")
    A_("Gruende NOT_VERIFIED neu vs alt (gleich?): " + str(new_sum["reason_counts"] == old_sum["reason_counts"]))
    A_(f"  neu: {json.dumps(new_sum['reason_counts'], ensure_ascii=False)}")
    A_("")
    A_("Grenzfaelle echte Daten:")
    for k, v in edge.items():
        if k == "trades_minuten_verteilung":
            A_(f"  {k}: {json.dumps(v, ensure_ascii=False)}")
        else:
            A_(f"  {k}: {v}")
    A_("")
    A_(f"Tests: {json.dumps(tests, ensure_ascii=False)}")
    text = "\n".join(L) + "\n"
    with open(os.path.join(PROJ, "raw", "lauf.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
