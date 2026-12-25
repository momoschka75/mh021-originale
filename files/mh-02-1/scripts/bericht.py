#!/usr/bin/env python3
"""MH-02.1: baut REPORT.md, REPORT.pdf und SHA256SUMS.txt (nur in files/mh-02-1/)."""
import hashlib
import json
import os
import stat
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
E = json.load(open(os.path.join(OUT, "ergebnis.json"), encoding="utf-8"))
LAUF = open(os.path.join(OUT, "raw", "lauf.txt"), encoding="utf-8").read()
TESTS = open(os.path.join(OUT, "tests", "testergebnis.txt"), encoding="utf-8").read()

TEST_TITEL = [
    ("01", "Trade am Minutenanfang", "14:00:00.000 nutzt 13:58; 14:00:00.001 nutzt 13:59; nie die laufende Minute"),
    ("02", "Trade innerhalb der Minute", "nutzt vorherige Kerze"),
    ("03", "Trade am Minutenwechsel", "streng: 14:01:00.000 -> 13:59; erst 14:01:00.001 -> 14:00"),
    ("04", "Mehrere Trades in derselben Minute", "gleicher vorheriger Kurs fuer alle"),
    ("05", "Fehlende vorherige Kerze", "NOT_VERIFIED, kein Schaetzwert; alte Fassung meldete faelschlich HIT"),
    ("06", "Unabhaengigkeit von aktueller/zukuenftiger Kerze", "Aenderung der laufenden Kerze aendert das neue Ergebnis nicht"),
    ("07", "Unklare Zeitstempel", "fehlende time oder falsche timestamp-Sekunde -> NOT_VERIFIED"),
    ("08", "Doppelte Zeile", "NOT_VERIFIED (doppelte_zeile)"),
    ("09", "Trade ohne Signatur", "NOT_VERIFIED (trade_nicht_eindeutig)"),
    ("10", "Schwelle 11x ueber Minutengrenze", "11,04x HIT, 10,80x NO_HIT mit zwei verschiedenen Kursen"),
    ("11", "Alt/neu koennen Status aendern", "synthetisch: alt 8,43x NO_HIT -> neu 11,04x HIT"),
    ("12", "Alte Fassung reproduziert MH-02", "424 Mints, 7.632 Felder, 0 Abweichungen"),
    ("13", "Echtdaten-Korrektur", "Status gleich, 212 SOL-Einstiege mit Kurs 13:59, keine neuen Gruende"),
]


def build_md():
    L = []
    A = L.append
    D = E["datenbasis"]
    C = E["aenderungen"]
    G = C["gewinnertypen"]
    ED = E["grenzfaelle_echtdaten"]

    A("# MH-02.1 - Kompaktpruefung der zeitlichen Preisberechnung (SOL/USD)")
    A("")
    A(f"Stand: {E['erstellt_utc']}. Auftrag: Pruefen und korrigieren, ob die SOL/USD-Umrechnung aus MH-02 "
      "fuer einen Trade den Schlusskurs derselben Minute (Zukunftsinformation) verwendet. "
      "Alle neuen Dateien stehen in `files/mh-02-1/`. MH-01-, MH-02- und MH-FREE-Dateien wurden nicht geaendert; "
      "keine Server- oder Produktivaenderungen; keine Kaeufe oder kostenpflichtigen Daten.")
    A("")
    A("## 1. Kurzergebnis")
    A("")
    A("**Der Fehler ist bestaetigt und korrigiert. Auf dem vorhandenen kostenlosen Datensatz aendern sich keine "
      "Status, keine Multiples und keine Gewinnerzahlen; 212 von 424 Mints haben korrigierte USD-Betraege (+0,1757 %).**")
    A("")
    A("| Frage | Antwort |")
    A("|---|---|")
    A("| Fehler in MH-02? | **Ja.** Kurs = Schliesskurs der Minute, in der der Trade liegt. Dieser Schlusskurs steht erst am Minutenende fest. |")
    A(f"| Betroffene Trades im Datensatz | {ED['trades_SOL_alter_kurs_minute_gleich_trade_minute']} von {ED['trades_gesamt']} Trades mit Quote SOL nutzten den Schlusskurs ihrer eigenen Minute; alle Trades liegen in Minute 14:00 UTC und enden um 14:00:17 UTC. |")
    A("| Korrektur | Kurs der letzten vollstaendig abgeschlossenen Minute, die **strikt vor** dem Trade abgeschlossen ist. Fuer 14:00:00.019-14:00:17.863 ist das 13:59 (57,02 USD statt 56,92 USD). Exakt auf einer Minutengrenze gilt die noch davor liegende Kerze. |")
    A("| Grenzfall Minutenwechsel | Streng konservativ: 14:01:00.000 nutzt 13:59; erst 14:01:00.001 nutzt 14:00. Ebenso nutzt 14:00:00.000 die Kerze 13:58. |")
    A("| Wirkung auf Status | 0 Aenderungen: bestaetigte Gewinner 0 -> 0; NO_HIT 7 -> 7; NOT_VERIFIED 417 -> 417; Kandidaten 0 -> 0. |")
    A("| Wirkung auf Multiples | 0 Aenderungen (alle Trades liegen in derselben Minute, der Kursfaktor kuerzt sich). |")
    A("| Geaenderte USD-Werte | 212 Mints (erster Buy in SOL): Einstiegs- und Hoechstpreis in USD +0,1757 %. 212 Mints unveraendert (23 USD-Quote, 189 ohne bepreisten ersten Buy). |")
    A("| Neue NOT_VERIFIED durch die Korrektur | 0. Fehlende vorherige Kerze, unklare Zeitstempel oder nicht eindeutige Trades kamen im Datensatz nicht vor; die Regeln dafuer sind getestet. |")
    A("| Tests | 13 von 13 bestanden (`tests/testergebnis.txt`: `Ran 13 tests ... OK`). |")
    A("| Replikation | Die alte Fassung reproduziert MH-02 exakt: 424 Mints, 7.632 Felder, 0 Abweichungen. |")
    A("")
    A("## 2. Was untersucht und tatsaechlich ausgefuehrt wurde")
    A("")
    A("**Codepruefung (statisch gelesen, nichts geaendert):**")
    A("")
    A("- `files/mh02/mh02_sol_usd.py`: baut die Kurstabelle; Schluessel ist der Minutenanfang, Wert der Coinbase-Schliesskurs `[time, low, high, open, close, volume]`.")
    A("- `files/mh02/mh02_auswertung.py`: `minute_of(time_ms) = floor(time_ms / 1000 / 60) * 60`; in `evaluate_mint` wird fuer jeden Trade `rates.get(minute_of(t['time']))` verwendet, auch fuer den ersten Buy und fuer den Hoechstpreis.")
    A("- `files/mh02/MH-02-PRUEFBERICHT.md`: beschreibt die Regel ausdruecklich als 'SOL/USD-Schlusskurs der Minute (UTC)'. Die Regel war also dokumentiert; der Zeitfehler steckt in der Zuordnung.")
    A("- Neue Datei `files/mh-02-1/scripts/mh021_auswertung.py`: getrennte Funktionen fuer alt (`same_minute`) und neu (`previous_closed`); Regeln M2 unveraendert uebernommen; zusaetzliche Pruefung von Zeitstempel und Eindeutigkeit.")
    A("")
    A("**Testausfuehrung (ausgefuehrt am 25.12.2026, Ergebnis in `tests/testergebnis.txt`):**")
    A("")
    A("| Nr | Test | Ergebnis |")
    A("|---|---|---|")
    for nr, titel, erg in TEST_TITEL:
        A(f"| {nr} | {titel} | bestanden: {erg} |")
    A("")
    A("**Laufzeitwirkung (ausgefuehrt auf dem vorhandenen Datensatz, Protokoll in `raw/lauf.txt`):**")
    A("")
    A(f"- Eingabe: `files/mh02/solana-sample.jsonl` ({D['events']} Events, {D['trades']} Trades, {D['mints']} Mints) und "
      f"`files/mh02/sol-usd-kurse.json` ({D['kerzen']} Kerzen, Coinbase SOL-USD 1m, Gegenprobe OKX mit max. {D['gegenprobe_max_rel_pct']} % Unterschied).")
    A(f"- Handelszeitraum: {ED['datenzeitraum_utc']['von']} bis {ED['datenzeitraum_utc']['bis']}; alle {ED['trades_in_minute_14_00_utc']} Trades in Minute 14:00 UTC.")
    A(f"- Alte Fassung: Kurs {D['kurs_alt_14_00']} (Schlusskurs 14:00). Neue Fassung: Kurs {D['kurs_neu_13_59']} (Schlusskurs 13:59, abgeschlossen um 14:00:00). Unterschied {D['kurs_aenderung_prozent']} %.")
    A("- Die Laufzeitwirkung ist ein Ergebnis dieses Skriptlaufs. Eine unabhaengige Laufzeitreproduktion durch ChatGPT liegt nicht vor.")
    A("")
    A("## 3. Welche Berechnungsfehler wurden gefunden")
    A("")
    A("1. **Zukunftsinformation bei der USD-Umrechnung (Hauptfehler):** Ein Trade bei 14:00:08 bekam den Schlusskurs "
      "der Minute 14:00 (56,92 USD). Dieser Wert entsteht erst um 14:01:00 aus allen Trades der Minute; um 14:00:08 war "
      "er nicht bekannt. Im Datensatz betrifft das alle 2.724 SOL-Trades; die Trades enden 14:00:17,863, also rund "
      "42 Sekunden bevor dieser Kurs feststand.")
    A("2. **Mehrminuten-Daten koennen dadurch falsche Multiples und Status bekommen:** Der alte Code nimmt fuer den "
      "Einstieg und fuer jeden spaeteren Punkt jeweils den Schlusskurs von dessen eigener Minute. Liegen Einstieg und "
      "Hoechstpreis in verschiedenen Minuten, gehen zwei verschiedene Zukunftskurse in das Multiple ein. "
      "Synthetischer Test 11 zeigt den Extremfall: alt 8,43x (`NO_HIT`), korrekt 11,04x (`HIT`). Auf dem 18-Sekunden-Beispiel "
      "tritt das nicht auf, weil alles in einer Minute liegt.")
    A("3. **Fehlende Behandlung unsicherer Faelle:** Die alte Fassung hatte keine Pruefung auf fehlende vorherige Kerze "
      "(sie nahm die laufende, falls vorhanden), keine Pruefung auf unklare Zeitstempel und keine Pruefung auf nicht "
      "eindeutige Trades (fehlende Signatur). Fehlender Kurs hiess `sol_usd_kurs_fehlt` und wurde uebersprungen; eine "
      "klare Regel 'vorherige Kerze fehlt' gab es nicht.")
    A("")
    A("## 4. Welche Korrektur umgesetzt wurde")
    A("")
    A("- **Neue Kursregel (streng konservativ, Fassung 2):** Eine Kerze mit Beginn `m` endet bei `m + 60`. "
      "Zulaessig ist nur `m + 60 < t` (Schluss strikt vor dem Trade). Daraus folgt `minute = floor((time_ms - 1) / 60000) * 60 - 60`. "
      "Damit wird eine Kerze, die genau im Moment des Trades endet, noch nicht verwendet.")
    A("- **Grenzen:**")
    A("")
    A("| Trade-Zeit (UTC) | verwendete Kerze | Kurs |")
    A("|---|---|---|")
    A("| 14:00:00.000 | 13:58 (13:59 endet genau jetzt) | 57,04 |")
    A("| 14:00:00.001 | 13:59 | 57,02 |")
    A("| 14:00:08.000 | 13:59 | 57,02 |")
    A("| 14:00:59.999 | 13:59 | 57,02 |")
    A("| 14:01:00.000 | 13:59 (14:00 endet genau jetzt) | 57,02 |")
    A("| 14:01:00.001 | 14:00 | 56,92 |")
    A("")
    A("Diese Fassung legt den Grenzfall exakt am Minutenwechsel streng konservativ fest (in Fassung 1 nutzte 14:01:00.000 "
      "noch die Kerze 14:00). Auf dem Datensatz aendern sich die Zahlen dadurch nicht: Kein Trade liegt genau auf einer "
      "Minutengrenze (fruehester Trade 14:00:00.019).")
    A("")
    A("- **Fehlende vorherige Kerze:** Grund `vorherige_kerze_fehlt`, Status `NOT_VERIFIED`, kein Schaetzwert, Punkt wird nicht verwendet.")
    A("- **Unklarer Zeitstempel:** fehlende oder nicht ganzzahlige `time`, oder `timestamp` (Sekunde) passt nicht zu `time // 1000` -> Grund `zeitstempel_unklar`, Status `NOT_VERIFIED`.")
    A("- **Nicht eindeutiger Trade:** leere oder fehlende Signatur -> Grund `trade_nicht_eindeutig`; exakte Doppelzeile -> wie in MH-02 `doppelte_zeile`; beides `NOT_VERIFIED`.")
    A("- **Unveraendert aus MH-02:** erster Buy mit Preis nach create, einheitlich USD, fehlender Preis -> NOT_VERIFIED, "
      "Token-Quote -> NOT_VERIFIED, Curve+Pool in einer Zeitreihe, Schwellwert 11x, doppelte Zeilen zaehlen einmal.")
    A("")
    A("## 5. Alt gegen neu auf dem vorhandenen Datensatz")
    A("")
    A("| Kennzahl | alt (MH-02) | neu (korrigiert) |")
    A("|---|---:|---:|")
    A(f"| Bestaetigte Gewinner (HIT) | {G['bestaetigte_gewinner_alt']} | {G['bestaetigte_gewinner_neu']} |")
    A(f"| NO_HIT | {G['NO_HIT_alt']} | {G['NO_HIT_neu']} |")
    A(f"| NOT_VERIFIED | {G['NOT_VERIFIED_alt']} | {G['NOT_VERIFIED_neu']} |")
    A(f"| Kandidaten >= 11x (auch ungeprueft) | {G['hit_candidates_alt']} | {G['hit_candidates_neu']} |")
    A(f"| Hoechstes Multiple geprueft | {E['alt']['verified_multiple_max']:.6f}x | {E['neu']['verified_multiple_max']:.6f}x |")
    A(f"| Hoechstes Multiple aller Mints | {E['alt']['candidate_multiple_max']:.6f}x | {E['neu']['candidate_multiple_max']:.6f}x |")
    A("")
    A("Das hoechste gepruefte Multiple unterscheidet sich nur in der letzten Gleitkommastelle "
      "(8,063913556578935 gegen 8,063913556578933; relativ rund 2,5e-16, unter der Vergleichstoleranz 1e-12). "
      "Eine inhaltliche Aenderung ist das nicht.")
    A("")
    A("| Aenderung | Anzahl Mints |")
    A("|---|---:|")
    A(f"| Status geaendert | {C['status_geaendert']} |")
    A(f"| NOT_VERIFIED-Gruende geaendert | {C['reasons_geaendert']} |")
    A(f"| Kandidaten-Status geaendert | {C['hit_candidate_geaendert']} |")
    A(f"| Einstieg in USD geaendert | {C['first_usd_geaendert']} |")
    A(f"| Hoechstpreis in USD geaendert | {C['max_usd_geaendert']} |")
    A(f"| Multiple geaendert | {C['multiple_geaendert']} |")
    A(f"| Kursminute geaendert | {C['kursminute_geaendert']} |")
    A(f"| betroffene Mints gesamt | {C['betroffene_mints']} (alle mit erstem Buy in SOL) |")
    A(f"| nicht betroffen | {C['nicht_betroffen']} (23 mit erstem Buy in USD, 189 ohne bepreisten ersten Buy) |")
    A("")
    A("`vergleich.csv` enthaelt alle 424 Mints mit alt/neu fuer Status, Gruende, Einstieg USD, Hoechstpreis USD, Multiple, "
      "Kursminute und Kurs; Spalte `betroffen` = ja/nein. Die 212 betroffenen Zeilen stehen oben.")
    A("")
    A("## 6. Wie viele Faelle bleiben NOT_VERIFIED und warum")
    A("")
    A(f"**{G['NOT_VERIFIED_neu']} von 424 Mints** bleiben `NOT_VERIFIED`; die Gruende sind gegenueber MH-02 unveraendert:")
    A("")
    A("| Grund | Mints |")
    A("|---|---:|")
    for k, v in sorted(E["neu"]["reason_counts"].items(), key=lambda x: -x[1]):
        A(f"| `{k}` | {v} |")
    A("")
    A("Mehrfachnennung moeglich. Ursache ist die Datenbasis aus MH-02: Das Beispiel umfasst nur 18 Sekunden, deshalb fehlt "
      "bei 416 Mints `create` im Fenster. Die Korrektur der Kurszeit fuegt **keinen** neuen Grund hinzu: "
      "`vorherige_kerze_fehlt` 0, `zeitstempel_unklar` 0, `trade_nicht_eindeutig` 0. Alle 3.000 Trades haben konsistente "
      "Zeitstempel und eine Signatur; die Kerze 13:59 ist vorhanden.")
    A("")
    A("## 7. Grenzen der Datenbasis")
    A("")
    A("- **Nur 18 Sekunden, eine Minute:** 3.000 Trades, 424 Mints, 2026-12-11 14:00:00-14:00:17 UTC. Das zeigt Regeln, nicht die Gewinner.")
    A("- **Boersenkurse, keine On-Chain-Kurse:** Coinbase SOL-USD, Gegenprobe OKX SOL-USDT (hoechster Unterschied 0,088 %).")
    A("- **Keine Multiple-Aenderung auf echten Daten beobachtbar:** Weil alle Trades in derselben Minute liegen, kuerzt sich der Kursfaktor. Dass sich Multiples und Status aendern koennen, zeigen nur die synthetischen Tests 10 und 11.")
    A("- **Weitere MH-02-Grenzen bleiben:** fehlender Preis (67 Mints), Token-Quote (29 Mints), fehlende create/migrate, 7% fehlende Preise laut Quelle, Datenluecken des Anbieters, keine Aussage ueber Zeit nach dem 23.12.2026.")
    A("- **Keine erneute Hashes oder Downloads:** verwendet wurden nur die bereits vorhandenen MH-02-Dateien.")
    A("")
    A("## 8. Schlussfolgerung fuer die bisherige Gewinneranalyse")
    A("")
    A("1. **Auf dem vorhandenen Datensatz aendern sich die Gewinnerzahlen nicht:** 0 bestaetigte Gewinner, 0 Kandidaten, "
      "7 NO_HIT, 417 NOT_VERIFIED, hoechstes geprueftes Multiple 8,06x. Die Aussage aus MH-02 bleibt fuer dieses Beispiel bestehen.")
    A("2. **Die alte Berechnungsmethode war trotzdem methodisch falsch:** Sie verwendete systematisch den Schlusskurs "
      "der laufenden Minute. Dass die Status hier gleich bleiben, liegt nur daran, dass alle Trades in derselben Minute "
      "liegen und sich der Kursfaktor im Multiple kuerzt. Die absoluten USD-Betraege waren um 0,1757 % zu niedrig.")
    A("3. **Fuer Mehrminuten-Daten (z. B. der 92-Tage-Lauf) ist die alte Umrechnung nicht verwendbar.** Dort muessen "
      "Einstieg und Hoechstpreis mit der korrigierten Regel neu gerechnet werden; Status koennen sich aendern (Test 11). "
      "Bis dahin gilt jede alte Gewinnerzahl aus einer Berechnung mit 'Schlusskurs derselben Minute' als Korrektur-beduerftig.")
    A("4. **Die Korrektur ist umgesetzt und getestet:** vorherige abgeschlossene Minute, keine Schaetzung bei fehlender "
      "Kerze, NOT_VERIFIED bei unklaren Zeitstempeln oder nicht eindeutigen Trades.")
    A("")
    A("## 9. Dateien im Ordner und Pruefbefehle")
    A("")
    A("| Datei | Inhalt |")
    A("|---|---|")
    A("| `REPORT.md` / `REPORT.pdf` | dieser Bericht |")
    A("| `ergebnis.json` | maschinenlesbare Zusammenfassung |")
    A("| `vergleich.csv` | alle 424 Mints alt/neu, Spalte `betroffen` |")
    A("| `tests/test_mh021.py` | 13 Regressionstests |")
    A("| `tests/testergebnis.txt` | Protokoll des Testlaufs |")
    A("| `scripts/mh021_auswertung.py` | Regeln, alte und korrigierte Kurszeit |")
    A("| `scripts/lauf.py` | Lauf auf dem Datensatz, erzeugt ergebnis.json und vergleich.csv |")
    A("| `scripts/bericht.py` | baut Bericht und PDF |")
    A("| `raw/lauf.txt` | Protokoll des Laufs |")
    A("| `SHA256SUMS.txt` | Pruefsummen aller Dateien in diesem Ordner (ohne sich selbst) |")
    A("")
    A("```")
    A("python3 files/mh-02-1/tests/test_mh021.py -v")
    A("python3 files/mh-02-1/scripts/lauf.py")
    A("cd files/mh-02-1 && sha256sum -c SHA256SUMS.txt")
    A("```")
    A("")
    A("## 10. Prueflaufprotokoll")
    A("")
    A("```")
    for ln in LAUF.rstrip("\n").splitlines():
        A(ln)
    A("```")
    A("")
    text = "\n".join(L)
    with open(os.path.join(OUT, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print("MD_OK", len(text))


# ---------------- PDF (reines Python, Base-14-Schriften)

PAGE_W, PAGE_H = 595.28, 841.89
MARGIN_L, MARGIN_R = 40.0, 40.0
MARGIN_T, MARGIN_B = 46.0, 42.0
USABLE_W = PAGE_W - MARGIN_L - MARGIN_R
REPL = {"\u2265": ">=", "\u2264": "<=", "\u2192": "->", "\u2013": "-", "\u2014": "-", "\u201e": '"', "\u201c": '"',
        "\u201d": '"', "\u2026": "...", "\u00d7": "x", "\u00a0": " ", "\u2019": "'", "\u2018": "'"}


def clean(s):
    s = s.replace("**", "").replace("`", "")
    for k, v in REPL.items():
        s = s.replace(k, v)
    out = []
    for ch in s:
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            out.append(unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode("ascii"))
    return "".join(out)


def esc(s):
    b = clean(s).encode("cp1252", "replace")
    b = b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b.decode("latin-1")


class Doc:
    def __init__(self):
        self.pages = []
        self.new_page()

    def new_page(self):
        self.ops = []
        self.pages.append(self.ops)
        self.y = PAGE_H - MARGIN_T

    def ensure(self, h):
        if self.y - h < MARGIN_B:
            self.new_page()

    def text(self, x, y, s, font="F1", size=9.5):
        self.ops.append(("BT /%s %.2f Tf 1 0 0 1 %.2f %.2f Tm (%s) Tj ET" % (font, size, x, y, esc(s))).encode("cp1252", "replace"))

    def rect(self, x, y, w, h, fill=True):
        if fill:
            self.ops.append(("0.90 g %.2f %.2f %.2f %.2f re f 0 g" % (x, y, w, h)).encode())
        else:
            self.ops.append(("0.55 w %.2f %.2f %.2f %.2f re S" % (x, y, w, h)).encode())

    def line(self, x1, y1, x2, y2):
        self.ops.append(("0.55 w %.2f %.2f m %.2f %.2f l S" % (x1, y1, x2, y2)).encode())


def wrap(s, size, width, font="F1"):
    cpl = max(8, int(width / (size * (0.60 if font == "F3" else 0.54))))
    words = clean(s).split(" ")
    lines, cur = [], ""
    for w in words:
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= cpl:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if not lines:
        lines = [""]
    out = []
    for ln in lines:
        while len(ln) > cpl:
            out.append(ln[:cpl])
            ln = ln[cpl:]
        out.append(ln)
    return out


def heading(ln):
    n = 0
    while n < len(ln) and ln[n] == "#":
        n += 1
    if 1 <= n <= 3 and len(ln) > n and ln[n] == " ":
        return n, ln[n + 1:].strip()
    return None


def parse_md(text):
    blocks = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", code))
            continue
        h = heading(ln)
        if h:
            blocks.append(("h" + str(h[0]), h[1]))
            i += 1
            continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c.replace(" ", "")) <= set(":-") and len(c) >= 2 for c in cells if c):
                    rows.append(cells)
                i += 1
            blocks.append(("table", rows))
            continue
        if ln.lstrip().startswith("- "):
            blocks.append(("li", ln.strip()[2:]))
            i += 1
            continue
        if ln.lstrip()[:2] in ("1.", "2.", "3.", "4.") and len(ln) > 3 and ln[1] == ".":
            blocks.append(("p", ln.strip()))
            i += 1
            continue
        para = [ln.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "```", "- ")):
            para.append(lines[i].strip())
            i += 1
        blocks.append(("p", " ".join(para)))
    return blocks


def render(doc, blocks):
    for kind, val in blocks:
        if kind == "h1":
            doc.ensure(40)
            for w in wrap(val, 15.0, USABLE_W):
                doc.text(MARGIN_L, doc.y, w, "F2", 15.0)
                doc.y -= 19
            doc.y -= 4
            doc.line(MARGIN_L, doc.y, PAGE_W - MARGIN_R, doc.y)
            doc.y -= 12
        elif kind in ("h2", "h3"):
            size = 12.5 if kind == "h2" else 10.8
            doc.y -= 6
            doc.ensure(28)
            for w in wrap(val, size, USABLE_W):
                doc.text(MARGIN_L, doc.y, w, "F2", size)
                doc.y -= size + 4
            doc.y -= 3
        elif kind == "p":
            for w in wrap(val, 9.4, USABLE_W):
                doc.ensure(13)
                doc.text(MARGIN_L, doc.y, w, "F1", 9.4)
                doc.y -= 12.2
            doc.y -= 3.5
        elif kind == "li":
            for w in wrap("- " + val, 9.2, USABLE_W - 10):
                doc.ensure(12)
                doc.text(MARGIN_L + 8, doc.y, w, "F1", 9.2)
                doc.y -= 11.8
            doc.y -= 1.5
        elif kind == "code":
            for c in val:
                s = clean(c)
                chunks = [s[k:k + 104] for k in range(0, len(s), 104)] or [""]
                for ch in chunks:
                    doc.ensure(11)
                    doc.text(MARGIN_L + 8, doc.y, ch, "F3", 8.0)
                    doc.y -= 10
            doc.y -= 4
        elif kind == "table":
            if not val:
                continue
            ncol = max(len(r) for r in val)
            rows = [r + [""] * (ncol - len(r)) for r in val]
            fs = 6.6 if ncol >= 8 else (7.1 if ncol >= 6 else 7.7)
            pad = 2.4
            raw = []
            for j in range(ncol):
                mx = max(len(clean(r[j])) for r in rows)
                raw.append(min(max(mx, 5), 44 if j == 0 else 34))
            tot = sum(raw)
            widths = [max(30.0, USABLE_W * x / tot) for x in raw]
            scale = USABLE_W / sum(widths)
            widths = [w * scale for w in widths]
            lh = fs + 1.9
            for row in rows:
                cells, maxlines = [], 1
                for j, cell in enumerate(row):
                    cpl = max(4, int(widths[j] / (fs * 0.60)) - 1)
                    s = clean(cell)
                    ls = []
                    while len(s) > cpl:
                        ls.append(s[:cpl])
                        s = s[cpl:]
                    ls.append(s)
                    cells.append(ls)
                    maxlines = max(maxlines, len(ls))
                rh = maxlines * lh + 2 * pad
                if doc.y - rh < MARGIN_B:
                    doc.new_page()
                ytop = doc.y
                if row is rows[0]:
                    doc.rect(MARGIN_L, ytop - rh, USABLE_W, rh, fill=True)
                x = MARGIN_L
                for j, ls in enumerate(cells):
                    yy = ytop - pad - fs + 1.0
                    for t in ls:
                        doc.text(x + 1.6, yy, t, "F3", fs)
                        yy -= lh
                    x += widths[j]
                x = MARGIN_L
                for j in range(ncol):
                    doc.rect(x, ytop - rh, widths[j], rh, fill=False)
                    x += widths[j]
                doc.y -= rh
            doc.y -= 6


def build_pdf():
    text = open(os.path.join(OUT, "REPORT.md"), encoding="utf-8").read()
    doc = Doc()
    render(doc, parse_md(text))
    total = len(doc.pages)
    for idx, ops in enumerate(doc.pages, 1):
        ops.append(("BT /F1 7.5 Tf 1 0 0 1 %.2f %.2f Tm (%s) Tj ET" % (
            MARGIN_L, 24.0, esc(f"MH-02.1 - Zeitliche Preisberechnung - Seite {idx} von {total}"))).encode("cp1252", "replace"))
    objs = []

    def add_obj(data):
        objs.append(data)
        return len(objs)

    objs.extend([None] * 6)
    for idx, (name, base) in enumerate([("F1", "Helvetica"), ("F2", "Helvetica-Bold"), ("F3", "Courier"), ("F4", "Courier-Bold")], 3):
        objs[idx - 1] = ("<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % base).encode()
    page_ids = []
    for ops in doc.pages:
        stream = b"\n".join(ops)
        cid = add_obj(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        pid = add_obj(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R /F4 6 0 R >> >> /Contents %d 0 R >>" % (PAGE_W, PAGE_H, cid)).encode())
        page_ids.append(pid)
    objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % p for p in page_ids), len(page_ids))).encode()
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, data in enumerate(objs, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % i).encode() + data + b"\nendobj\n"
    xref_pos = len(out)
    out += ("xref\n0 %d\n" % (len(objs) + 1)).encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += ("%010d 00000 n \n" % off).encode()
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref_pos)).encode()
    pdf = os.path.join(OUT, "REPORT.pdf")
    with open(pdf, "wb") as f:
        f.write(out)
    print("PDF_OK", len(out), "bytes", len(doc.pages), "pages")


def build_sums():
    rows = []
    for dp, dn, fn in os.walk(OUT):
        for n in sorted(fn):
            p = os.path.join(dp, n)
            rel = os.path.relpath(p, OUT).replace(os.sep, "/")
            if rel == "SHA256SUMS.txt" or rel.endswith(".pyc") or "__pycache__" in rel:
                continue
            rows.append((rel, hashlib.sha256(open(p, "rb").read()).hexdigest()))
    rows.sort()
    with open(os.path.join(OUT, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
        for rel, h in rows:
            f.write(f"{h}  ./{rel}\n")
    print("SUMS_OK", len(rows))


if __name__ == "__main__":
    build_md()
    build_pdf()
    build_sums()
