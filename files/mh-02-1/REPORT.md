# MH-02.1 - Kompaktpruefung der zeitlichen Preisberechnung (SOL/USD)

Stand: 2026-12-25T15:21:23Z. Auftrag: Pruefen und korrigieren, ob die SOL/USD-Umrechnung aus MH-02 fuer einen Trade den Schlusskurs derselben Minute (Zukunftsinformation) verwendet. Alle neuen Dateien stehen in `files/mh-02-1/`. MH-01-, MH-02- und MH-FREE-Dateien wurden nicht geaendert; keine Server- oder Produktivaenderungen; keine Kaeufe oder kostenpflichtigen Daten.

## 1. Kurzergebnis

**Der Fehler ist bestaetigt und korrigiert. Auf dem vorhandenen kostenlosen Datensatz aendern sich keine Status, keine Multiples und keine Gewinnerzahlen; 212 von 424 Mints haben korrigierte USD-Betraege (+0,1757 %).**

| Frage | Antwort |
|---|---|
| Fehler in MH-02? | **Ja.** Kurs = Schliesskurs der Minute, in der der Trade liegt. Dieser Schlusskurs steht erst am Minutenende fest. |
| Betroffene Trades im Datensatz | 2724 von 3000 Trades mit Quote SOL nutzten den Schlusskurs ihrer eigenen Minute; alle Trades liegen in Minute 14:00 UTC und enden um 14:00:17 UTC. |
| Korrektur | Kurs der letzten vollstaendig abgeschlossenen Minute, die **strikt vor** dem Trade abgeschlossen ist. Fuer 14:00:00.019-14:00:17.863 ist das 13:59 (57,02 USD statt 56,92 USD). Exakt auf einer Minutengrenze gilt die noch davor liegende Kerze. |
| Grenzfall Minutenwechsel | Streng konservativ: 14:01:00.000 nutzt 13:59; erst 14:01:00.001 nutzt 14:00. Ebenso nutzt 14:00:00.000 die Kerze 13:58. |
| Wirkung auf Status | 0 Aenderungen: bestaetigte Gewinner 0 -> 0; NO_HIT 7 -> 7; NOT_VERIFIED 417 -> 417; Kandidaten 0 -> 0. |
| Wirkung auf Multiples | 0 Aenderungen (alle Trades liegen in derselben Minute, der Kursfaktor kuerzt sich). |
| Geaenderte USD-Werte | 212 Mints (erster Buy in SOL): Einstiegs- und Hoechstpreis in USD +0,1757 %. 212 Mints unveraendert (23 USD-Quote, 189 ohne bepreisten ersten Buy). |
| Neue NOT_VERIFIED durch die Korrektur | 0. Fehlende vorherige Kerze, unklare Zeitstempel oder nicht eindeutige Trades kamen im Datensatz nicht vor; die Regeln dafuer sind getestet. |
| Tests | 13 von 13 bestanden (`tests/testergebnis.txt`: `Ran 13 tests ... OK`). |
| Replikation | Die alte Fassung reproduziert MH-02 exakt: 424 Mints, 7.632 Felder, 0 Abweichungen. |

## 2. Was untersucht und tatsaechlich ausgefuehrt wurde

**Codepruefung (statisch gelesen, nichts geaendert):**

- `files/mh02/mh02_sol_usd.py`: baut die Kurstabelle; Schluessel ist der Minutenanfang, Wert der Coinbase-Schliesskurs `[time, low, high, open, close, volume]`.
- `files/mh02/mh02_auswertung.py`: `minute_of(time_ms) = floor(time_ms / 1000 / 60) * 60`; in `evaluate_mint` wird fuer jeden Trade `rates.get(minute_of(t['time']))` verwendet, auch fuer den ersten Buy und fuer den Hoechstpreis.
- `files/mh02/MH-02-PRUEFBERICHT.md`: beschreibt die Regel ausdruecklich als 'SOL/USD-Schlusskurs der Minute (UTC)'. Die Regel war also dokumentiert; der Zeitfehler steckt in der Zuordnung.
- Neue Datei `files/mh-02-1/scripts/mh021_auswertung.py`: getrennte Funktionen fuer alt (`same_minute`) und neu (`previous_closed`); Regeln M2 unveraendert uebernommen; zusaetzliche Pruefung von Zeitstempel und Eindeutigkeit.

**Testausfuehrung (ausgefuehrt am 25.12.2026, Ergebnis in `tests/testergebnis.txt`):**

| Nr | Test | Ergebnis |
|---|---|---|
| 01 | Trade am Minutenanfang | bestanden: 14:00:00.000 nutzt 13:58; 14:00:00.001 nutzt 13:59; nie die laufende Minute |
| 02 | Trade innerhalb der Minute | bestanden: nutzt vorherige Kerze |
| 03 | Trade am Minutenwechsel | bestanden: streng: 14:01:00.000 -> 13:59; erst 14:01:00.001 -> 14:00 |
| 04 | Mehrere Trades in derselben Minute | bestanden: gleicher vorheriger Kurs fuer alle |
| 05 | Fehlende vorherige Kerze | bestanden: NOT_VERIFIED, kein Schaetzwert; alte Fassung meldete faelschlich HIT |
| 06 | Unabhaengigkeit von aktueller/zukuenftiger Kerze | bestanden: Aenderung der laufenden Kerze aendert das neue Ergebnis nicht |
| 07 | Unklare Zeitstempel | bestanden: fehlende time oder falsche timestamp-Sekunde -> NOT_VERIFIED |
| 08 | Doppelte Zeile | bestanden: NOT_VERIFIED (doppelte_zeile) |
| 09 | Trade ohne Signatur | bestanden: NOT_VERIFIED (trade_nicht_eindeutig) |
| 10 | Schwelle 11x ueber Minutengrenze | bestanden: 11,04x HIT, 10,80x NO_HIT mit zwei verschiedenen Kursen |
| 11 | Alt/neu koennen Status aendern | bestanden: synthetisch: alt 8,43x NO_HIT -> neu 11,04x HIT |
| 12 | Alte Fassung reproduziert MH-02 | bestanden: 424 Mints, 7.632 Felder, 0 Abweichungen |
| 13 | Echtdaten-Korrektur | bestanden: Status gleich, 212 SOL-Einstiege mit Kurs 13:59, keine neuen Gruende |

**Laufzeitwirkung (ausgefuehrt auf dem vorhandenen Datensatz, Protokoll in `raw/lauf.txt`):**

- Eingabe: `files/mh02/solana-sample.jsonl` (3011 Events, 3000 Trades, 424 Mints) und `files/mh02/sol-usd-kurse.json` (11 Kerzen, Coinbase SOL-USD 1m, Gegenprobe OKX mit max. 0.088 % Unterschied).
- Handelszeitraum: 2026-12-11T14:00:00Z bis 2026-12-11T14:00:17Z; alle 3000 Trades in Minute 14:00 UTC.
- Alte Fassung: Kurs 56.92 (Schlusskurs 14:00). Neue Fassung: Kurs 57.02 (Schlusskurs 13:59, abgeschlossen um 14:00:00). Unterschied 0.1757 %.
- Die Laufzeitwirkung ist ein Ergebnis dieses Skriptlaufs. Eine unabhaengige Laufzeitreproduktion durch ChatGPT liegt nicht vor.

## 3. Welche Berechnungsfehler wurden gefunden

1. **Zukunftsinformation bei der USD-Umrechnung (Hauptfehler):** Ein Trade bei 14:00:08 bekam den Schlusskurs der Minute 14:00 (56,92 USD). Dieser Wert entsteht erst um 14:01:00 aus allen Trades der Minute; um 14:00:08 war er nicht bekannt. Im Datensatz betrifft das alle 2.724 SOL-Trades; die Trades enden 14:00:17,863, also rund 42 Sekunden bevor dieser Kurs feststand.
2. **Mehrminuten-Daten koennen dadurch falsche Multiples und Status bekommen:** Der alte Code nimmt fuer den Einstieg und fuer jeden spaeteren Punkt jeweils den Schlusskurs von dessen eigener Minute. Liegen Einstieg und Hoechstpreis in verschiedenen Minuten, gehen zwei verschiedene Zukunftskurse in das Multiple ein. Synthetischer Test 11 zeigt den Extremfall: alt 8,43x (`NO_HIT`), korrekt 11,04x (`HIT`). Auf dem 18-Sekunden-Beispiel tritt das nicht auf, weil alles in einer Minute liegt.
3. **Fehlende Behandlung unsicherer Faelle:** Die alte Fassung hatte keine Pruefung auf fehlende vorherige Kerze (sie nahm die laufende, falls vorhanden), keine Pruefung auf unklare Zeitstempel und keine Pruefung auf nicht eindeutige Trades (fehlende Signatur). Fehlender Kurs hiess `sol_usd_kurs_fehlt` und wurde uebersprungen; eine klare Regel 'vorherige Kerze fehlt' gab es nicht.

## 4. Welche Korrektur umgesetzt wurde

- **Neue Kursregel (streng konservativ, Fassung 2):** Eine Kerze mit Beginn `m` endet bei `m + 60`. Zulaessig ist nur `m + 60 < t` (Schluss strikt vor dem Trade). Daraus folgt `minute = floor((time_ms - 1) / 60000) * 60 - 60`. Damit wird eine Kerze, die genau im Moment des Trades endet, noch nicht verwendet.
- **Grenzen:**

| Trade-Zeit (UTC) | verwendete Kerze | Kurs |
|---|---|---|
| 14:00:00.000 | 13:58 (13:59 endet genau jetzt) | 57,04 |
| 14:00:00.001 | 13:59 | 57,02 |
| 14:00:08.000 | 13:59 | 57,02 |
| 14:00:59.999 | 13:59 | 57,02 |
| 14:01:00.000 | 13:59 (14:00 endet genau jetzt) | 57,02 |
| 14:01:00.001 | 14:00 | 56,92 |

Diese Fassung legt den Grenzfall exakt am Minutenwechsel streng konservativ fest (in Fassung 1 nutzte 14:01:00.000 noch die Kerze 14:00). Auf dem Datensatz aendern sich die Zahlen dadurch nicht: Kein Trade liegt genau auf einer Minutengrenze (fruehester Trade 14:00:00.019).

- **Fehlende vorherige Kerze:** Grund `vorherige_kerze_fehlt`, Status `NOT_VERIFIED`, kein Schaetzwert, Punkt wird nicht verwendet.
- **Unklarer Zeitstempel:** fehlende oder nicht ganzzahlige `time`, oder `timestamp` (Sekunde) passt nicht zu `time // 1000` -> Grund `zeitstempel_unklar`, Status `NOT_VERIFIED`.
- **Nicht eindeutiger Trade:** leere oder fehlende Signatur -> Grund `trade_nicht_eindeutig`; exakte Doppelzeile -> wie in MH-02 `doppelte_zeile`; beides `NOT_VERIFIED`.
- **Unveraendert aus MH-02:** erster Buy mit Preis nach create, einheitlich USD, fehlender Preis -> NOT_VERIFIED, Token-Quote -> NOT_VERIFIED, Curve+Pool in einer Zeitreihe, Schwellwert 11x, doppelte Zeilen zaehlen einmal.

## 5. Alt gegen neu auf dem vorhandenen Datensatz

| Kennzahl | alt (MH-02) | neu (korrigiert) |
|---|---:|---:|
| Bestaetigte Gewinner (HIT) | 0 | 0 |
| NO_HIT | 7 | 7 |
| NOT_VERIFIED | 417 | 417 |
| Kandidaten >= 11x (auch ungeprueft) | 0 | 0 |
| Hoechstes Multiple geprueft | 8.063914x | 8.063914x |
| Hoechstes Multiple aller Mints | 10.774623x | 10.774623x |

Das hoechste gepruefte Multiple unterscheidet sich nur in der letzten Gleitkommastelle (8,063913556578935 gegen 8,063913556578933; relativ rund 2,5e-16, unter der Vergleichstoleranz 1e-12). Eine inhaltliche Aenderung ist das nicht.

| Aenderung | Anzahl Mints |
|---|---:|
| Status geaendert | 0 |
| NOT_VERIFIED-Gruende geaendert | 0 |
| Kandidaten-Status geaendert | 0 |
| Einstieg in USD geaendert | 212 |
| Hoechstpreis in USD geaendert | 212 |
| Multiple geaendert | 0 |
| Kursminute geaendert | 212 |
| betroffene Mints gesamt | 212 (alle mit erstem Buy in SOL) |
| nicht betroffen | 212 (23 mit erstem Buy in USD, 189 ohne bepreisten ersten Buy) |

`vergleich.csv` enthaelt alle 424 Mints mit alt/neu fuer Status, Gruende, Einstieg USD, Hoechstpreis USD, Multiple, Kursminute und Kurs; Spalte `betroffen` = ja/nein. Die 212 betroffenen Zeilen stehen oben.

## 6. Wie viele Faelle bleiben NOT_VERIFIED und warum

**417 von 424 Mints** bleiben `NOT_VERIFIED`; die Gruende sind gegenueber MH-02 unveraendert:

| Grund | Mints |
|---|---:|
| `kein_create_im_datensatz` | 416 |
| `kein_buy_mit_preis_nach_create` | 189 |
| `fehlender_preis` | 67 |
| `sell_vor_erstem_buy` | 59 |
| `bepreister_trade_vor_erstem_buy` | 56 |
| `quote_nicht_in_usd` | 29 |

Mehrfachnennung moeglich. Ursache ist die Datenbasis aus MH-02: Das Beispiel umfasst nur 18 Sekunden, deshalb fehlt bei 416 Mints `create` im Fenster. Die Korrektur der Kurszeit fuegt **keinen** neuen Grund hinzu: `vorherige_kerze_fehlt` 0, `zeitstempel_unklar` 0, `trade_nicht_eindeutig` 0. Alle 3.000 Trades haben konsistente Zeitstempel und eine Signatur; die Kerze 13:59 ist vorhanden.

## 7. Grenzen der Datenbasis

- **Nur 18 Sekunden, eine Minute:** 3.000 Trades, 424 Mints, 2026-12-11 14:00:00-14:00:17 UTC. Das zeigt Regeln, nicht die Gewinner.
- **Boersenkurse, keine On-Chain-Kurse:** Coinbase SOL-USD, Gegenprobe OKX SOL-USDT (hoechster Unterschied 0,088 %).
- **Keine Multiple-Aenderung auf echten Daten beobachtbar:** Weil alle Trades in derselben Minute liegen, kuerzt sich der Kursfaktor. Dass sich Multiples und Status aendern koennen, zeigen nur die synthetischen Tests 10 und 11.
- **Weitere MH-02-Grenzen bleiben:** fehlender Preis (67 Mints), Token-Quote (29 Mints), fehlende create/migrate, 7% fehlende Preise laut Quelle, Datenluecken des Anbieters, keine Aussage ueber Zeit nach dem 23.12.2026.
- **Keine erneute Hashes oder Downloads:** verwendet wurden nur die bereits vorhandenen MH-02-Dateien.

## 8. Schlussfolgerung fuer die bisherige Gewinneranalyse

1. **Auf dem vorhandenen Datensatz aendern sich die Gewinnerzahlen nicht:** 0 bestaetigte Gewinner, 0 Kandidaten, 7 NO_HIT, 417 NOT_VERIFIED, hoechstes geprueftes Multiple 8,06x. Die Aussage aus MH-02 bleibt fuer dieses Beispiel bestehen.
2. **Die alte Berechnungsmethode war trotzdem methodisch falsch:** Sie verwendete systematisch den Schlusskurs der laufenden Minute. Dass die Status hier gleich bleiben, liegt nur daran, dass alle Trades in derselben Minute liegen und sich der Kursfaktor im Multiple kuerzt. Die absoluten USD-Betraege waren um 0,1757 % zu niedrig.
3. **Fuer Mehrminuten-Daten (z. B. der 92-Tage-Lauf) ist die alte Umrechnung nicht verwendbar.** Dort muessen Einstieg und Hoechstpreis mit der korrigierten Regel neu gerechnet werden; Status koennen sich aendern (Test 11). Bis dahin gilt jede alte Gewinnerzahl aus einer Berechnung mit 'Schlusskurs derselben Minute' als Korrektur-beduerftig.
4. **Die Korrektur ist umgesetzt und getestet:** vorherige abgeschlossene Minute, keine Schaetzung bei fehlender Kerze, NOT_VERIFIED bei unklaren Zeitstempeln oder nicht eindeutigen Trades.

## 9. Dateien im Ordner und Pruefbefehle

| Datei | Inhalt |
|---|---|
| `REPORT.md` / `REPORT.pdf` | dieser Bericht |
| `ergebnis.json` | maschinenlesbare Zusammenfassung |
| `vergleich.csv` | alle 424 Mints alt/neu, Spalte `betroffen` |
| `tests/test_mh021.py` | 13 Regressionstests |
| `tests/testergebnis.txt` | Protokoll des Testlaufs |
| `scripts/mh021_auswertung.py` | Regeln, alte und korrigierte Kurszeit |
| `scripts/lauf.py` | Lauf auf dem Datensatz, erzeugt ergebnis.json und vergleich.csv |
| `scripts/bericht.py` | baut Bericht und PDF |
| `raw/lauf.txt` | Protokoll des Laufs |
| `SHA256SUMS.txt` | Pruefsummen aller Dateien in diesem Ordner (ohne sich selbst) |

```
python3 files/mh-02-1/tests/test_mh021.py -v
python3 files/mh-02-1/scripts/lauf.py
cd files/mh-02-1 && sha256sum -c SHA256SUMS.txt
```

## 10. Prueflaufprotokoll

```
MH-02.1 - Lauf auf dem kostenlosen Datensatz aus MH-02
Zeit (UTC): 2026-12-25T15:21:23Z
alt = Schlusskurs derselben Minute (MH-02); neu = letzte abgeschlossene Minute vor dem Trade

Datenbasis: 3011 Events, 3000 Trades, 424 Mints, 11 Kerzen (Coinbase SOL-USD 1m)
Handelszeitraum: 2026-12-11T14:00:00Z bis 2026-12-11T14:00:17Z; alle Trades in Minute 14:00 UTC: 3000
Kurs alt (14:00): 56.92; Kurs neu (13:59): 57.02; Aenderung: 0.1757 %

Replikation MH-02 mit alter Fassung: 424 Mints, 7632 Felder verglichen, Abweichungen: 0 -> OK

Status alt/neu:
  alt: {"NOT_VERIFIED": 417, "NO_HIT": 7}; HIT: 0; Kandidaten: 0
  neu: {"NOT_VERIFIED": 417, "NO_HIT": 7}; HIT: 0; Kandidaten: 0
  verified_multiple_max alt/neu: 8.063913556578935 / 8.063913556578933
  candidate_multiple_max alt/neu: 10.774623422546055 / 10.774623422546055

Aenderungen:
  status_geaendert: 0
  reasons_geaendert: 0
  hit_candidate_geaendert: 0
  first_usd_geaendert: 212
  max_usd_geaendert: 212
  multiple_geaendert: 0
  kursminute_geaendert: 212
  betroffene_mints: 212
  nicht_betroffen: 212
  betroffene Mints nach erstem Buy: SOL=212, USD=0, ohne ersten Buy=0

Gruende NOT_VERIFIED neu vs alt (gleich?): True
  neu: {"kein_create_im_datensatz": 416, "bepreister_trade_vor_erstem_buy": 56, "sell_vor_erstem_buy": 59, "fehlender_preis": 67, "kein_buy_mit_preis_nach_create": 189, "quote_nicht_in_usd": 29}

Grenzfaelle echte Daten:
  trades_gesamt: 3000
  trades_in_minute_14_00_utc: 3000
  trades_minuten_verteilung: {"2026-12-11T14:00:00Z": 3000}
  trades_am_minutenanfang: 0
  trades_innerhalb_minute: 3000
  trades_am_minutenwechsel: 0
  trades_exakt_am_minutenanfang: 0
  trades_deren_kerze_erst_am_trade_ende: 0
  mehrere_trades_in_derselben_minute_mints: 235
  trades_SOL_gesamt: 2724
  trades_SOL_alter_kurs_minute_gleich_trade_minute: 2724
  trades_SOL_neuer_kurs_minute_vor_trade: 2724
  trades_ohne_vorherige_kerze: 0
  mints_mit_vorherige_kerze_fehlt: 0
  mints_mit_zeitstempel_unklar: 0
  mints_mit_trade_nicht_eindeutig: 0
  datenzeitraum_utc: {'von': '2026-12-11T14:00:00Z', 'bis': '2026-12-11T14:00:17Z'}

Tests: {"datei": "tests/testergebnis.txt", "ausgefuehrt": true, "anzahl": 13, "status": "OK"}
```
