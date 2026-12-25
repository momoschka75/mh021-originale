#!/usr/bin/env python3
"""MH-02.1 - Regressionstests fuer die zeitliche SOL/USD-Preisberechnung.

Ausfuehren:  python3 files/mh-02-1/tests/test_mh021.py -v
Oder:        python3 -m unittest discover -s files/mh-02-1/tests -v

Deckt ab: Trade am Minutenanfang, innerhalb der Minute, am Minutenwechsel,
fehlende vorherige Kerze, mehrere Trades in einer Minute, Unabhaengigkeit von
der aktuellen/zukuenftigen Kerze, unklare Zeitstempel, doppelte/nicht
eindeutige Trades, Schwelle 11x ueber Minutengrenze und Replikation der
alten MH-02-Ergebnisse auf dem echten Beispiel.
"""
import json
import math
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)                    # files/mh-02-1
FILES = os.path.dirname(PROJ)                   # files
ORIG = os.path.join(FILES, "mh02")
sys.path.insert(0, os.path.join(PROJ, "scripts"))

import mh021_auswertung as A  # noqa: E402

M = "MintTest1111111111111111111111111111111111pump"
T0 = 1796997600000                              # 2026-12-11 14:00:00.000 UTC (ms)
M_PREV2 = T0 // 1000 - 120                      # Minute 13:58
M_PREV = T0 // 1000 - 60                        # Minute 13:59
M_CUR = T0 // 1000                              # Minute 14:00
M_NEXT = T0 // 1000 + 60                        # Minute 14:01
RATES = {M_PREV2: 45.0, M_PREV: 50.0, M_CUR: 60.0, M_NEXT: 70.0}
LINE = [0]


def nxt():
    LINE[0] += 1
    return LINE[0]


def create(mint=M, t=T0 - 120000, sec=None):
    e = {"action": "create", "time": t, "mint": mint, "_line": nxt()}
    e["timestamp"] = t // 1000 if sec is None else sec
    return e


def trade(action="buy", price=0.001, quote="SOL", venue="curve", mint=M, t=T0,
          trader="Trader1", sig=None, tok=1000.0, sec=None):
    e = {"action": action, "time": t, "mint": mint, "trader": trader, "venue": venue,
         "tokenAmount": tok, "tokenAmountRaw": str(int(tok * 1e6)), "decimals": 6,
         "quoteAmount": (price * tok if price is not None else None), "quote": quote,
         "price": price, "solAmount": 0.01, "signature": sig if sig is not None else f"sig{LINE[0] + 1}",
         "_line": nxt()}
    e["timestamp"] = t // 1000 if sec is None else sec
    return e


def reset():
    LINE[0] = 0


def run(evs, mint=M, mode="previous_closed", rates=None, check_time=True):
    return A.evaluate_mint(mint, evs, RATES if rates is None else rates, mode=mode, check_time=check_time)


class ZeitlicheKursberechnung(unittest.TestCase):

    def test_01_trade_am_minutenanfang_nutzt_vorherige_kerze(self):
        reset()
        # exakt 14:00:00.000: Kerze 13:59 endet genau jetzt, also nicht "vor" dem Trade -> 13:58
        evs = [create(), trade("buy", 0.001, t=T0), trade("buy", 0.02, t=T0 + 5000)]
        new = run(evs, mode="previous_closed", check_time=True)
        old = run(evs, mode="same_minute", check_time=False)
        self.assertEqual(new["first_rate_minute"], M_PREV2)
        self.assertEqual(new["first_rate"], 45.0)
        self.assertAlmostEqual(new["first_usd_price"], 0.045)
        # spaeterer Trade 14:00:05 nutzt 13:59 (50.0): (0.02*50)/(0.001*45) = 22.222x
        self.assertAlmostEqual(new["ath_multiple_usd"], 0.02 * 50.0 / (0.001 * 45.0))
        # 1 ms spaeter ist 13:59 streng vor dem Trade abgeschlossen
        reset()
        evs2 = [create(), trade("buy", 0.001, t=T0 + 1)]
        new2 = run(evs2)
        self.assertEqual(new2["first_rate_minute"], M_PREV)
        self.assertEqual(new2["first_rate"], 50.0)
        # alt nutzt den noch nicht feststehenden Schlusskurs der laufenden Minute (60.0)
        self.assertEqual(old["first_rate_minute"], M_CUR)
        self.assertAlmostEqual(old["first_usd_price"], 0.06)

    def test_02_trade_innerhalb_der_minute_nutzt_vorherige_kerze(self):
        reset()
        evs = [create(), trade("buy", 0.002, t=T0 + 30500)]
        new = run(evs)
        self.assertEqual(new["first_rate_minute"], M_PREV)
        self.assertAlmostEqual(new["first_usd_price"], 0.002 * 50.0)

    def test_03_trade_am_minutenwechsel(self):
        # streng konservativ: die Kerze muss STRIKT vor dem Trade abgeschlossen sein
        reset()
        # 14:00:59.999 -> 13:59
        a = run([create(), trade("buy", 0.001, t=T0 + 59999)])
        self.assertEqual(a["first_rate_minute"], M_PREV)
        self.assertEqual(a["first_rate"], 50.0)
        reset()
        # 14:01:00.000 -> Kerze 14:00 schliesst genau jetzt, also noch nicht vor dem Trade -> 13:59
        b = run([create(), trade("buy", 0.001, t=T0 + 60000)])
        self.assertEqual(b["first_rate_minute"], M_PREV)
        self.assertEqual(b["first_rate"], 50.0)
        reset()
        # 14:01:00.001 -> 14:00 ist jetzt eindeutig vorher abgeschlossen
        c = run([create(), trade("buy", 0.001, t=T0 + 60001)])
        self.assertEqual(c["first_rate_minute"], M_CUR)
        self.assertEqual(c["first_rate"], 60.0)

    def test_04_mehrere_trades_in_derselben_minute_gleicher_kurs(self):
        reset()
        evs = [create(),
               trade("buy", 0.001, t=T0 + 1000),
               trade("buy", 0.005, t=T0 + 15000),
               trade("buy", 0.02, t=T0 + 59000)]
        new = run(evs)
        self.assertEqual(new["first_rate_minute"], M_PREV)
        self.assertEqual(new["priced_points_from_first_buy"], 3)
        self.assertAlmostEqual(new["first_usd_price"], 0.001 * 50.0)
        self.assertAlmostEqual(new["max_usd_price"], 0.02 * 50.0)
        self.assertAlmostEqual(new["ath_multiple_usd"], 20.0)

    def test_05_fehlende_vorherige_kerze_not_verified(self):
        reset()
        evs = [create(), trade("buy", 0.001, t=T0 + 1000), trade("buy", 0.02, t=T0 + 2000)]
        rates = {M_CUR: 60.0, M_NEXT: 70.0}        # 13:59 fehlt
        new = run(evs, rates=rates)
        self.assertEqual(new["status"], "NOT_VERIFIED")
        self.assertIn("vorherige_kerze_fehlt", new["reasons"])
        self.assertIsNone(new["first_usd_price"])
        self.assertIsNone(new["ath_multiple_usd"])
        self.assertEqual(new["priced_points_from_first_buy"], 0)
        # alt haette einfach die laufende Minute genommen -> kein Fehler, hier sogar falscher HIT
        old = run(evs, rates=rates, mode="same_minute", check_time=False)
        self.assertEqual(old["reasons"], [])
        self.assertEqual(old["status"], "HIT")

    def test_06_unabhaengig_von_aktueller_und_zukuenftiger_kerze(self):
        reset()
        evs = [create(), trade("buy", 0.001, t=T0 + 1000), trade("buy", 0.02, t=T0 + 4000)]
        r1 = {M_PREV: 50.0, M_CUR: 60.0, M_NEXT: 70.0}
        r2 = {M_PREV: 50.0, M_CUR: 99.0, M_NEXT: 123.0}   # aktuelle und naechste Kerze anders
        n1 = run(evs, rates=r1)
        n2 = run(evs, rates=r2)
        self.assertEqual(n1["status"], n2["status"])
        self.assertEqual(n1["first_usd_price"], n2["first_usd_price"])
        self.assertEqual(n1["max_usd_price"], n2["max_usd_price"])
        self.assertEqual(n1["ath_multiple_usd"], n2["ath_multiple_usd"])
        # Gegenprobe: die alte Fassung haengt von der aktuellen Kerze ab (Zukunftsinfo)
        o1 = run(evs, rates=r1, mode="same_minute", check_time=False)
        o2 = run(evs, rates=r2, mode="same_minute", check_time=False)
        self.assertNotEqual(o1["first_usd_price"], o2["first_usd_price"])

    def test_07_unklare_zeitstempel_not_verified(self):
        reset()
        c0 = create()
        # fehlende time
        t = trade("buy", 0.001)
        del t["time"]
        new = run([c0, t, trade("buy", 0.02)])
        self.assertEqual(new["status"], "NOT_VERIFIED")
        self.assertIn("zeitstempel_unklar", new["reasons"])
        self.assertIsNone(new["first_usd_price"])
        # timestamp (Sekunde) passt nicht zu time (Millisekunde)
        reset()
        c1 = create()
        bad = trade("buy", 0.001, t=T0 + 1000, sec=(T0 // 1000) + 5)
        new2 = run([c1, bad, trade("buy", 0.02)])
        self.assertEqual(new2["status"], "NOT_VERIFIED")
        self.assertIn("zeitstempel_unklar", new2["reasons"])

    def test_08_doppelte_zeile_not_verified(self):
        reset()
        c0 = create()
        a = trade("buy", 0.001, t=T0 + 1000, sig="dup")
        b = dict(a)
        b["_line"] = nxt()
        new = run([c0, a, b, trade("buy", 0.02)])
        self.assertEqual(new["duplicate_rows"], 1)
        self.assertIn("doppelte_zeile", new["reasons"])
        self.assertEqual(new["status"], "NOT_VERIFIED")

    def test_09_nicht_eindeutiger_trade_ohne_signatur(self):
        reset()
        new = run([create(), trade("buy", 0.001, sig=""), trade("buy", 0.02)])
        self.assertEqual(new["status"], "NOT_VERIFIED")
        self.assertIn("trade_nicht_eindeutig", new["reasons"])

    def test_10_schwelle_ueber_minutengrenze(self):
        reset()
        # Einstieg 14:00:10 (Kurs 13:59 = 50); spaeterer Kauf 14:01:10 (Kurs 14:00 = 60)
        evs = [create(),
               trade("buy", 0.001, t=T0 + 10000),
               trade("buy", 0.0092, t=T0 + 70000)]
        new = run(evs)
        self.assertEqual(new["status"], "HIT")
        self.assertAlmostEqual(new["ath_multiple_usd"], (0.0092 * 60.0) / (0.001 * 50.0))
        self.assertGreaterEqual(new["ath_multiple_usd"], 11.0)
        reset()
        evs2 = [create(),
                trade("buy", 0.001, t=T0 + 10000),
                trade("buy", 0.0090, t=T0 + 70000)]
        new2 = run(evs2)
        self.assertEqual(new2["status"], "NO_HIT")
        self.assertLess(new2["ath_multiple_usd"], 11.0)

    def test_11_alt_und_neu_koennen_status_aendern(self):
        reset()
        rates = {M_PREV: 50.0, M_CUR: 60.0, M_NEXT: 55.0}
        evs = [create(),
               trade("buy", 0.001, t=T0 + 10000),
               trade("buy", 0.0092, t=T0 + 70000)]
        old = run(evs, mode="same_minute", rates=rates, check_time=False)
        new = run(evs, mode="previous_closed", rates=rates)
        # alt: (0.0092*55)/(0.001*60) = 8.43x NO_HIT; neu: (0.0092*60)/(0.001*50) = 11.04x HIT
        self.assertEqual(old["status"], "NO_HIT")
        self.assertEqual(new["status"], "HIT")
        self.assertAlmostEqual(old["ath_multiple_usd"], 0.0092 * 55.0 / (0.001 * 60.0))
        self.assertAlmostEqual(new["ath_multiple_usd"], 0.0092 * 60.0 / (0.001 * 50.0))

    # ---------- Tests auf dem echten kostenlosen Datensatz ----------

    @classmethod
    def setUpClass(cls):
        events = []
        with open(os.path.join(ORIG, "solana-sample.jsonl"), encoding="utf-8") as f:
            for ln, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    e = json.loads(line)
                    e["_line"] = ln
                    events.append(e)
        cls.events = events
        with open(os.path.join(ORIG, "sol-usd-kurse.json"), encoding="utf-8") as f:
            rdoc = json.load(f)
        cls.rates = {int(k): v for k, v in rdoc["candles"].items()}
        with open(os.path.join(ORIG, "mh02-ergebnis.json"), encoding="utf-8") as f:
            cls.published = json.load(f)

    def test_12_alte_fassung_reproduziert_mh02_genau(self):
        rows, summ = A.evaluate(self.events, self.rates, mode="same_minute", check_time=False)
        got = {r["mint"]: r for r in rows}
        pub = {r["mint"]: r for r in self.published["per_mint"]}
        self.assertEqual(set(got), set(pub))
        self.assertEqual(len(got), 424)
        fields = ["status", "reasons", "hit_candidate", "trades", "duplicate_rows", "missing_price_trades",
                  "quotes", "venues", "has_create", "has_migrate", "first_buy_line", "first_buy_action",
                  "first_buy_quote", "first_buy_venue", "first_usd_price", "max_usd_price",
                  "ath_multiple_usd", "priced_points_from_first_buy"]
        mism = 0
        for m, p in pub.items():
            g = got[m]
            for f in fields:
                a, b = g.get(f), p.get(f)
                if isinstance(a, float) or isinstance(b, float):
                    if a is None or b is None or not math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-18):
                        mism += 1
                elif a != b:
                    mism += 1
        self.assertEqual(mism, 0)
        self.assertEqual(summ["status_counts"], self.published["comparison"]["new"]["status_counts"])
        self.assertEqual(summ["verified_hits"], [])
        self.assertEqual(summ["hit_candidates"], [])

    def test_13_echtdaten_korrektur(self):
        old_rows, old_s = A.evaluate(self.events, self.rates, mode="same_minute", check_time=False)
        new_rows, new_s = A.evaluate(self.events, self.rates, mode="previous_closed", check_time=True)
        old = {r["mint"]: r for r in old_rows}
        new = {r["mint"]: r for r in new_rows}
        self.assertEqual(set(old), set(new))
        # Status unveraendert auf diesem Datensatz (alle Trades in derselben Minute)
        self.assertEqual(old_s["status_counts"], {"NOT_VERIFIED": 417, "NO_HIT": 7})
        self.assertEqual(new_s["status_counts"], old_s["status_counts"])
        self.assertEqual(new_s["verified_hits"], [])
        self.assertEqual(new_s["hit_candidates"], [])
        # keine neuen NOT_VERIFIED-Gruende durch die Korrektur
        self.assertNotIn("vorherige_kerze_fehlt", new_s["reason_counts"])
        self.assertNotIn("zeitstempel_unklar", new_s["reason_counts"])
        self.assertNotIn("trade_nicht_eindeutig", new_s["reason_counts"])
        # der korrigierte Kurs ist 13:59 (57.02), nie 14:00 (56.92)
        self.assertEqual(self.rates[M_PREV], 57.02)
        self.assertEqual(self.rates[M_CUR], 56.92)
        sol_changed = 0
        usd_same = 0
        mult_changed = 0
        for m, n in new.items():
            o = old[m]
            if o["first_rate"] is not None:
                self.assertEqual(o["first_rate_minute"], M_CUR)
                self.assertEqual(n["first_rate_minute"], M_PREV)
                self.assertEqual(n["first_rate"], 57.02)
                self.assertTrue(math.isclose(n["first_usd_price"], o["first_usd_price"] * 57.02 / 56.92, rel_tol=1e-12))
                sol_changed += 1
            else:
                self.assertEqual(o["first_usd_price"], n["first_usd_price"])
                usd_same += 1
            if o["ath_multiple_usd"] is not None and n["ath_multiple_usd"] is not None:
                if not math.isclose(o["ath_multiple_usd"], n["ath_multiple_usd"], rel_tol=1e-12):
                    mult_changed += 1
            self.assertEqual(o["status"], n["status"])
        self.assertEqual(mult_changed, 0)
        self.assertEqual(sol_changed + usd_same, 424)


if __name__ == "__main__":
    unittest.main(verbosity=2)
