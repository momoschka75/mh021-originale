#!/usr/bin/env python3
"""MH-02: Regressionstests der Auswertungslogik M2 auf synthetischen Ereignissen (nur Standardbibliothek)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mh02_auswertung import evaluate_mint, evaluate, method_m1, minute_of, THRESHOLD  # noqa: E402

M = "MintTest1111111111111111111111111111111111pump"
M2 = "MintTest2222222222222222222222222222222222pump"
T0 = 1796997600000  # 2026-12-11 14:00:00 UTC
RATE = 50.0
RATES = {minute_of(T0): RATE, minute_of(T0 + 60000): RATE + 1.0}
LINE = [0]


def line():
    LINE[0] += 1
    return LINE[0]


def create(mint=M, t=T0):
    return {"action": "create", "timestamp": t // 1000, "time": t, "mint": mint,
            "creator": "Creator", "name": "Test", "symbol": "TST", "uri": "x", "decimals": 6,
            "_line": line()}


def migrate(mint=M, t=T0 + 5000):
    return {"action": "migrate", "timestamp": t // 1000, "time": t, "mint": mint, "_line": line()}


def trade(action="buy", price=0.001, quote="SOL", venue="curve", mint=M, t=T0 + 1000,
          sol=0.01, sig=None, trader="Trader1", tok=1000.0):
    return {"action": action, "timestamp": t // 1000, "time": t, "block": 480227900 + LINE[0],
            "txIndex": 1, "signature": sig or f"sig{LINE[0]}", "mint": mint, "trader": trader,
            "venue": venue, "tokenAmount": tok, "tokenAmountRaw": str(int(tok * 1e6)),
            "decimals": 6, "quoteAmount": (price * tok if price is not None else None),
            "quote": quote, "price": price, "solAmount": sol, "feeLamports": 5000,
            "tipLamports": 0, "platform": None, "platformFeeLamports": 0, "tags": [],
            "_line": line()}


def reset():
    LINE[0] = 0


def reasons_of(evs, mint=M):
    return evaluate_mint(mint, evs, RATES)["reasons"]


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ((" | " + detail) if detail else ""))
    return cond


def main():
    ok = True
    reset()
    # T1a: erster Trade ist ein Verkauf -> alter Preis waere der Verkaufspreis; neu: NOT_VERIFIED
    evs = [create(), trade("sell", 0.002), trade("buy", 0.001), trade("buy", 0.02)]
    old = method_m1(evs)[M]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T1a alt nimmt Verkaufspreis als Einstieg",
                old["first_action"] == "sell" and old["first_price"] == 0.002 and abs(old["multiple"] - 10.0) < 1e-9)
    ok &= check("T1a neu verlangt ersten BUY und meldet Unsicherheit",
                new["first_buy_action"] == "buy" and new["first_usd_price"] == 0.001 * RATE
                and new["ath_multiple_usd"] == 20.0 and new["status"] == "NOT_VERIFIED"
                and "sell_vor_erstem_buy" in new["reasons"], str(new["reasons"]))

    reset()
    # T1b: saubere Reihenfolge create -> buy -> sell -> hoeherer buy
    evs = [create(), trade("buy", 0.001), trade("sell", 0.002), trade("buy", 0.012)]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T1b sauberer 12x-Treffer wird HIT",
                new["status"] == "HIT" and new["hit_candidate"] and abs(new["ath_multiple_usd"] - 12.0) < 1e-9,
                str(new["reasons"]))

    reset()
    # T2: erster BUY ohne Preis -> naechster bepreister BUY; Coin NOT_VERIFIED
    evs = [create(), trade("buy", None), trade("buy", 0.001), trade("buy", 0.02)]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T2 fehlender Preis -> NOT_VERIFIED, kein Verlierer",
                new["status"] == "NOT_VERIFIED" and new["missing_price_trades"] == 1
                and "fehlender_preis" in new["reasons"] and new["first_usd_price"] == 0.001 * RATE
                and new["hit_candidate"], str(new["reasons"]))

    reset()
    # T3: SOL und USD gemischt -> alt vergleicht Aepfel mit Birnen, neu rechnet in USD
    evs = [create(), trade("buy", 0.001, quote="SOL"), trade("buy", 0.10, quote="USD")]
    old = method_m1(evs)[M]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T3 alt mischt Quoten (100x)",
                old["hit_11x"] and abs(old["multiple"] - 100.0) < 1e-9)
    ok &= check("T3 neu rechnet USD: 0.05 -> 0.10 = 2x, NO_HIT",
                new["status"] == "NO_HIT" and abs(new["first_usd_price"] - 0.05) < 1e-12
                and abs(new["ath_multiple_usd"] - 2.0) < 1e-9, str(new["reasons"]))

    reset()
    # T4: Quote in anderem Token -> nicht in USD umrechenbar -> NOT_VERIFIED
    evs = [create(), trade("buy", 0.001, quote="SOL"), trade("buy", 5.0, quote="token")]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T4 Token-Quote -> NOT_VERIFIED",
                new["status"] == "NOT_VERIFIED" and "quote_nicht_in_usd" in new["reasons"]
                and new["priced_points_from_first_buy"] == 1, str(new["reasons"]))

    reset()
    # T5: exakte Doppelzeile -> einmal zaehlen, Flag
    c0 = create()
    a = trade("buy", 0.001)
    b = trade("buy", 0.001, sig=a["signature"], t=T0 + 1000)
    evs = [c0, a, b, trade("buy", 0.02)]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T5 Doppelzeile erkannt und nur einmal gezaehlt",
                new["duplicate_rows"] == 1 and new["trades"] == 2 and "doppelte_zeile" in new["reasons"]
                and new["status"] == "NOT_VERIFIED" and abs(new["ath_multiple_usd"] - 20.0) < 1e-9,
                str(new["reasons"]))

    reset()
    # T6a: Curve und Pool werden in einer Zeitreihe zusammengefuehrt
    evs = [create(), trade("buy", 0.001, venue="curve"), migrate(), trade("buy", 0.02, venue="pool")]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T6a Curve + Pool ergeben zusammen 20x HIT",
                new["status"] == "HIT" and abs(new["ath_multiple_usd"] - 20.0) < 1e-9
                and new["venues"] == {"curve": 1, "pool": 1}, str(new))

    reset()
    # T6b: Pool-Trade vor MIGRATE -> Widerspruch
    evs = [create(), trade("buy", 0.001, venue="curve"), trade("buy", 0.02, venue="pool"), migrate()]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T6b Pool-Trade vor MIGRATE -> NOT_VERIFIED",
                new["status"] == "NOT_VERIFIED" and "pool_vor_migrate" in new["reasons"], str(new["reasons"]))

    reset()
    # T6c: Venue-Wechsel ohne MIGRATE -> Widerspruch
    evs = [create(), trade("buy", 0.001, venue="curve"), trade("buy", 0.02, venue="pool")]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T6c Venue-Wechsel ohne MIGRATE -> NOT_VERIFIED",
                new["status"] == "NOT_VERIFIED" and "migrate_fehlt_bei_venuewechsel" in new["reasons"],
                str(new["reasons"]))

    reset()
    # T7: kein CREATE im Datensatz -> Start nicht belegbar
    evs = [trade("buy", 0.001), trade("buy", 0.02)]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T7 kein CREATE -> NOT_VERIFIED, Kandidat getrennt",
                new["status"] == "NOT_VERIFIED" and "kein_create_im_datensatz" in new["reasons"]
                and new["hit_candidate"] and new["ath_multiple_usd"] == 20.0, str(new["reasons"]))

    reset()
    # T8: Schwelle (Gleitkomma: exakt 11.0 kann 10.999999999999998 ergeben, darum 11.01 / 10.99)
    evs = [create(), trade("buy", 0.001), trade("buy", 0.01101)]
    h = evaluate_mint(M, evs, RATES)
    evs2 = [create(), trade("buy", 0.001), trade("buy", 0.01099)]
    n = evaluate_mint(M, evs2, RATES)
    ok &= check("T8 Schwelle: 11.01x = HIT, 10.99x = NO_HIT",
                h["status"] == "HIT" and n["status"] == "NO_HIT", f"{h['status']} / {n['status']}")

    reset()
    # T9: SOL/USD-Kurs fuer die Minute fehlt
    far = T0 + 3600 * 1000
    evs = [create(t=T0), trade("buy", 0.001, t=far), trade("buy", 0.02, t=far + 1000)]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T9 fehlender SOL/USD-Kurs -> NOT_VERIFIED",
                new["status"] == "NOT_VERIFIED" and "sol_usd_kurs_fehlt" in new["reasons"], str(new["reasons"]))

    reset()
    # T10: eine Signatur mit zwei Mints ist gueltig, kein Duplikat
    sig = "sharedsig"
    evs = [create(mint=M), create(mint=M2),
           trade("buy", 0.001, mint=M, sig=sig), trade("buy", 0.05, mint=M2, sig=sig, trader="Trader2",
                                                         tok=10.0),
           trade("buy", 0.02, mint=M, sig="s2")]
    r1 = evaluate_mint(M, evs, RATES)
    r2 = evaluate_mint(M2, evs, RATES)
    ok &= check("T10 gleiche Signatur, zwei Mints -> beide sauber verarbeitet",
                r1["duplicate_rows"] == 0 and r2["duplicate_rows"] == 0
                and r1["status"] == "HIT" and r2["status"] == "NO_HIT", f"{r1['status']} / {r2['status']}")

    reset()
    # T11: zwei CREATE-Zeilen -> Widerspruch
    evs = [create(), create(), trade("buy", 0.001), trade("buy", 0.02)]
    new = evaluate_mint(M, evs, RATES)
    ok &= check("T11 zwei CREATE -> NOT_VERIFIED",
                new["status"] == "NOT_VERIFIED" and "mehrere_create" in new["reasons"], str(new["reasons"]))

    reset()
    # T12: Gesamtlauf: nur gepruefte HIT zaehlen, Kandidaten getrennt
    evs = [create(mint=M), trade("buy", 0.001, mint=M), trade("buy", 0.02, mint=M),
           create(mint=M2), trade("buy", 0.001, mint=M2), trade("buy", 0.02, mint=M2),
           trade("buy", None, mint=M2)]
    mints, summ = evaluate(evs, RATES)
    ok &= check("T12 Gesamtstatus: 1 HIT geprueft, 1 Kandidat NOT_VERIFIED",
                summ["status_counts"].get("HIT") == 1 and summ["status_counts"].get("NOT_VERIFIED") == 1
                and summ["verified_hits"] == [M] and summ["hit_candidates"].count(M2) == 1,
                str(summ["status_counts"]))
    print("RESULT:", "OK" if ok else "FEHLER")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
