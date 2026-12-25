# MH-02 – Berechnungslogik final prüfen (Shrine, Solana)

Stand: 2026-12-23. Aufbauend auf MH-01. Nur lesende öffentliche Abrufe (Shrine-Beispiel, Coinbase- und OKX-Kerzen). Keine Käufe, keine Installation, keine Serveränderung.

## 1. Kurzfassung

Die Auswertung wurde nach den drei Vorgaben korrigiert und am kostenlosen Beispiel getestet. Ergebnis: **0 geprüfte Treffer ab 11x, 0 Kandidaten, 417 von 424 Mints `NOT_VERIFIED`, 7 geprüft `NO_HIT`.**

| Prüfpunkt | Alter Stand (MH-01) | Neuer Stand (MH-02) |
|---|---|---|
| Einstiegspreis | erster Trade mit Preis, auch ein Verkauf | erster **BUY mit Preis nach CREATE**; Verkauf davor oder fehlendes CREATE ⇒ `NOT_VERIFIED` |
| Preiswährung | SOL, USD und Token-Preise direkt verglichen | einheitlich USD: SOL-Preis × SOL/USD-Kurs der Minute; Token-Quote ⇒ `NOT_VERIFIED` |
| Fehlender Preis | Trade übersprungen, Coin konnte als Nicht-Treffer gelten | `fehlender_preis` ⇒ Coin `NOT_VERIFIED`, getrennt untersucht |
| Doppelte Zeilen | nicht geprüft | exakte Doppelzeile zählt einmal und setzt `NOT_VERIFIED`; gleiche Signatur mit anderen Mints/Tradern ist gültig |
| Curve und Pool | eine Liste, ohne Prüfung | eine Zeitreihe in Kettenreihenfolge, plus Prüfung gegen `migrate` |
| Trefferzählung | `hit_11x` ohne Status | `HIT` nur bei geprüften Coins; `hit_candidate` (≥11x trotz Lücken) wird getrennt geführt |
| Mints im Beispiel | 424 | 424 (unverändert) |
| Treffer ≥11x | 0 | 0 geprüft, 0 Kandidaten |
| Erster Preis geändert | – | 219 Mints (gleiche Quote verglichen) |
| Multiple geändert | – | 41 Mints (gleiche Quote verglichen) |

## 2. Die Regeln M2

1. **Reihenfolge:** Dateireihenfolge ist Kettenreihenfolge. Geprüft im Beispiel: 3.000 Blöcke nicht-fallend, `txIndex` in allen 3.000 Trades vorhanden.
2. **Einstieg:** erster `buy` mit `price` nach `create`. Fehlt `create`, ist der Start nicht belegt ⇒ `NOT_VERIFIED`. Steht vor dem ersten Buy ein bepreister Trade oder ein Verkauf, ist der Einstieg unsicher ⇒ `NOT_VERIFIED`. Ein Verkaufspreis wird nie als Einstieg genommen.
3. **USD:** `quote = USD` ⇒ Preis direkt. `quote = SOL` ⇒ Preis × SOL/USD-Schlusskurs der Minute (UTC). `quote = token` oder Kurs fehlt ⇒ nicht in USD umrechenbar ⇒ `NOT_VERIFIED`.
4. **Fehlender Preis:** `price = null` bei irgendeinem Trade ⇒ `NOT_VERIFIED` (Grund `fehlender_preis`). Solche Coins werden nie als Verlierer gezählt.
5. **Doppelte Zeilen:** gleiche `signature`, `mint`, `trader`, `action`, `time`, `tokenAmountRaw`, `solAmount`, `quoteAmount`, `price` ⇒ eine Zeile zählt, Grund `doppelte_zeile`. Mehrere Zeilen einer Signatur mit verschiedenen Mints oder Tradern sind laut Shrine normal und zählen einzeln.
6. **Curve und Pool:** alle Trades eines Mints, egal ob `curve` oder `pool`, laufen in einer Zeitreihe. Widerspruch und damit `NOT_VERIFIED`: Pool-Trade vor `migrate`, Curve-Trade nach `migrate`, Venue-Wechsel ohne `migrate`, mehrere `create` oder `migrate`.
7. **Status:** `HIT` (geprüft, ≥11x), `NO_HIT` (geprüft, <11x), `NOT_VERIFIED` (mindestens ein Grund). `hit_candidate` markiert ≥11x auch bei Lücken; diese Coins werden einzeln nachgeprüft.

Der Schwellenwert ist 11,0x (entspricht 1.000 % Kursgewinn, also 11-fachem Einstiegspreis). Die Prüfung nutzt Gleitkommazahlen; ein Wert wie 11,000000000000002 gilt als Treffer, 10,999999999999998 nicht. Bei echten Kursen spielt das keine Rolle, ist aber bekannt.

## 3. SOL/USD-Kurs (zeitlich passend)

- **Quelle:** Coinbase Exchange, Produkt `SOL-USD`, 1-Minuten-Kerzen, Schlusskurs der Minute. Abruf: `https://api.exchange.coinbase.com/products/SOL-USD/candles?start=2026-12-11T13:55:00Z&end=2026-12-11T14:05:00Z&granularity=60` (HTTP 200, 11 Kerzen).
- **Zuordnung:** Minute = `floor(time_ms / 1000 / 60) * 60`. Für den Beispielzeitraum 14:00:00–14:00:17 UTC gilt der Kurs 56,92 USD je SOL.
- **Gegenprobe:** OKX `SOL-USDT`, 1-Minuten-Kerzen. Für die 11 gemeinsamen Minuten höchster Unterschied 0,088 % (14:00 UTC: Coinbase 56,92, OKX 56,95). Beide Quellen sind Börsenpreise, kein On-Chain-Kurs.
- **Für den Lauf über 92 Tage:** Es fehlen noch rund 131.000 Minutenkurse (92 Tage). Coinbase liefert höchstens 300 Kerzen je Abruf, also etwa 440 Abrufe. Die Kurstabelle ist dann eine eigene Datei mit SHA-256, die mit ins Ergebnis muss. Eine Stunde Auflösung wäre ungenauer und wird nicht empfohlen.

## 4. Regressionstest (17 Prüfungen, alle bestanden)

Tests auf künstlichen Ereignissen mit festem Kurs 50 USD/SOL. Aufruf: `python3 mh02_tests.py`, Ergebnis `RESULT: OK`.

| Test | Prüft | Ergebnis |
|---|---|---|
| T1a | Erster Trade ist Verkauf: alt nimmt Verkaufspreis (10x), neu nutzt ersten Buy und setzt `sell_vor_erstem_buy` | bestanden |
| T1b | Sauberer Ablauf create→buy→sell→buy mit 12x | HIT, bestanden |
| T2 | Erster Buy ohne Preis: nächster bepreister Buy, `fehlender_preis`, Kandidat getrennt | bestanden |
| T3 | SOL- und USD-Trade gemischt: alt 100x (falsch), neu 2x in USD | bestanden |
| T4 | Token-Quote ⇒ `quote_nicht_in_usd` | bestanden |
| T5 | Exakte Doppelzeile: einmal gezählt, `doppelte_zeile` | bestanden |
| T6a | Curve-Buy 0,001 dann Pool-Buy 0,02 nach `migrate` ⇒ zusammen 20x HIT | bestanden |
| T6b | Pool-Trade vor `migrate` ⇒ `pool_vor_migrate` | bestanden |
| T6c | Venue-Wechsel ohne `migrate` ⇒ `migrate_fehlt_bei_venuewechsel` | bestanden |
| T7 | Kein `create` ⇒ `kein_create_im_datensatz`, Kandidat getrennt | bestanden |
| T8 | Schwelle: 11,01x = HIT, 10,99x = NO_HIT | bestanden |
| T9 | Fehlender SOL/USD-Kurs ⇒ `sol_usd_kurs_fehlt` | bestanden |
| T10 | Gleiche Signatur, zwei Mints, zwei Trader ⇒ kein Duplikat, beide sauber | bestanden |
| T11 | Zwei `create` ⇒ `mehrere_create` | bestanden |
| T12 | Gesamtlauf: 1 HIT geprüft, 1 Kandidat `NOT_VERIFIED` | bestanden |

Zwei Testfehler beim ersten Lauf lagen im Testaufbau (falsche Zeilenreihenfolge, Rundung genau an 11,0) und wurden in den Tests behoben, nicht in der Logik.

## 5. Vergleich am echten Beispiel (3.011 Zeilen, 424 Mints)

| Kennzahl | Wert |
|---|---:|
| Mints gesamt | 424 |
| Davon alt mit Preis | 376 |
| Alt: erster bepreister Trade ist ein Verkauf | 185 |
| Alt: Treffer ≥11x | 0 |
| Neu: `HIT` (geprüft) | 0 |
| Neu: `NO_HIT` (geprüft) | 7 |
| Neu: `NOT_VERIFIED` | 417 |
| Neu: Kandidaten ≥11x (auch ungeprüft) | 0 |
| Neu: höchstes Multiple geprüft | 8,06x |
| Neu: höchstes Multiple aller Mints | 10,77x (nicht geprüft) |
| Erster Preis geändert (gleiche Quote) | 219 Mints |
| Multiple geändert (gleiche Quote) | 41 Mints |

Gründe für `NOT_VERIFIED` (Mehrfachnennung möglich):

| Grund | Mints |
|---|---:|
| `kein_create_im_datensatz` | 416 |
| `kein_buy_mit_preis_nach_create` | 189 |
| `fehlender_preis` | 67 |
| `sell_vor_erstem_buy` | 59 |
| `bepreister_trade_vor_erstem_buy` | 56 |
| `quote_nicht_in_usd` | 29 |
| `doppelte_zeile`, `pool_vor_migrate`, `curve_nach_migrate`, `migrate_fehlt_bei_venuewechsel`, `mehrere_create`, `trade_vor_create`, `sol_usd_kurs_fehlt` | 0 |

Die 7 geprüften Coins (alle `NO_HIT`, alle nur auf der Curve, alle in SOL, ohne Lücken und mit `create` im Fenster):

| Mint | Trades | Multiple | Einstieg (USD) |
|---|---:|---:|---:|
| `vfe7kRPnK8xCaBCb84Vu7Gx2orLJmqmNx448FKYpump` | 11 | 8,06x | 1,602e-06 |
| `FtB5qfmByRNZu6uWab2fHfHBo2BJ3BPN18mRqhHopump` | 42 | 1,83x | 1,597e-06 |
| `iABd378uke1MX9yWEoEQJKK6pSCrCzNJh8WxQXDc9Qp` | 6 | 1,54x | 2,011e-06 |
| `7TZUWe9xVqwiecmZLgKkL82wFewziTrB68FPDo6jpump` | 20 | 1,37x | 2,110e-06 |
| `ASjqCjc5fzsYUiDiJwNUeHyCpGC6nxbrZS1o1SiTpump` | 33 | 1,15x | 1,597e-06 |
| `GbLq27pPAKkE2iRpZ83moAe6Y5Kou1S5QeJbErfBpump` | 3 | 1,00x | 1,595e-06 |
| `EYuJ9FhYzMg7SZjrd3TEbL68ffLY1C23CiwjZwxtxfym` | 1 | 1,00x | 1,591e-06 |

Größte Änderungen durch die Korrektur (gleiche Quote): `CA3Kv9Ug…` alt 1,00x → neu 1,64x, `FVPptV7a…` alt 2,15x → neu 2,69x, `6hgfRvqU…` alt 2,99x → neu 3,35x. Ursache jeweils: Der alte Einstieg war ein Verkaufspreis, der neue ist der erste Buy. Alle drei sind `NOT_VERIFIED`, weil `create` im 18-Sekunden-Fenster fehlt.

## 6. Verbleibende Grenzen

1. **18-Sekunden-Beispiel:** Es zeigt die Regeln, nicht die Gewinner. 417 von 424 Mints sind `NOT_VERIFIED`, fast alle weil `create` außerhalb des Fensters liegt. Das ist ein Fenstereffekt, kein Datenfehler. Im 92-Tage-Lauf liegen Launch und Trades am selben Tag vor.
2. **Kurse von Börsen:** SOL/USD kommt von Coinbase, Gegenprobe OKX (0,09 % Abweichung). Ein On-Chain-SOL-Preis wäre näher an den Trades, ist aber ohne zusätzliche Quelle nicht verfügbar. Bei 11x entspricht 0,1 % Kursfehler etwa 0,1 % im Multiple. Das ändert keinen klaren Treffer, kann aber einen Grenzfall knapp unter 11x verschieben.
3. **Token-Quote:** Trades, die in einer anderen Münze bezahlt wurden (im Beispiel 50 Trades, 29 Mints), sind ohne deren Kurs nicht in USD rechenbar. Betroffene Coins bleiben `NOT_VERIFIED`.
4. **Lücken bei `price`:** Laut Shrine fehlen rund 7 % der Preise. Jeder betroffene Coin wird `NOT_VERIFIED` und einzeln angesehen. Falls zu viele Coins dadurch ausfallen, wäre als nächster Schritt eine Ersatzrechnung aus `solAmount / tokenAmount` nötig; das ist eine neue Regel und nicht Teil von MH-02.
5. **Datenlücken des Anbieters:** 02.11.2026 hat 17 Stunden. Coins, die in der fehlenden Zeit launchten, haben kein `create` und werden `NOT_VERIFIED`.
6. **Datenumfang:** 216,3 GB komprimiert für 92 Tage. Die Auswertung muss gestreamt werden: nur `create`, `migrate`, `buy`, `sell` je Mint sammeln, Rohzeilen nach dem Filtern verwerfen.
7. **Was MH-02 nicht prüft:** Ob ein Coin nach dem 23.12.2026 weiter gestiegen ist (Zeitfenster endet am 23.12.), und Coins außerhalb der unterstützten Launchpads (nicht in der Quelle).

## 7. Dateien, Größen, SHA-256

| Datei | Bytes | SHA-256 |
|---|---:|---|
| `solana-sample.jsonl` (Shrine-Beispiel, unverändert, identisch zu MH-01) | 1.717.656 | `c86c137ead1dfb0c3dbee02d7a2024151790db19a8c3000da2157d6159fdc0aa` |
| `coinbase-solusd-1m.json` (Rohantwort Coinbase) | 540 | `fb939b11c116e29d1cee4e020cc0c50e4176aafa4555ae1e11d5bcbf79337fe4` |
| `okx-solusdt-1m.json` (Rohantwort OKX, Gegenprobe) | 4.028 | `48bfdb36bf9b6ac330f7e965d629b235c1d760ba3832906fa902b8bddfe857fb` |
| `sol-usd-kurse.json` (Kurstabelle mit Gegenprobe) | 3.342 | `b6ff7288a1449df154d6f1b12207211e393db5d887411df4d77a601ae952a90b` |
| `mh02_auswertung.py` (Regeln M2 und M1, Vergleich) | 15.073 | `bb1e9ca47257e933e8ce56784d48aa35d0d68dbf795d831f4a1b13d736fb2acf` |
| `mh02_sol_usd.py` (Kurstabelle bauen) | 2.360 | `73f1a83da60d79dd09973b39cd064881951e1a065a556de5902823e3e8abaf66` |
| `mh02_tests.py` (17 Regressionstests) | 9.616 | `7a8ff1099d175f886a914ca7b111ad449839a61bb3ae7e0c69bcdb84bc164e82` |
| `mh02-ergebnis.json` (Vergleich und alle 424 Mints) | 293.261 | `9ebe9a59137d0c8f30aec36e5a0b9fc78d130cf52095c38c4f0ab1df71a6c714` |
| `mh02-mints.csv` (alle 424 Mints flach) | 80.795 | `440fbeeb494ba7f6ae1f7f90177b4af14b0948e131c612e789b1d44ec7956215` |

Die vollständigen SHA-256-Werte aller Dateien stehen im Manifest `manifest-mh02.sha256`.
