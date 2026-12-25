#!/usr/bin/env python3
"""Baut die HTML-Vorlage fuer den MH-02-Pruefbericht (PDF ueber Chromium)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
import markdown  # noqa: E402

md = open(os.path.join(HERE, "MH-02-PRUEFBERICHT.md"), encoding="utf-8").read()
body = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])

r = json.load(open(os.path.join(HERE, "mh02-ergebnis.json"), encoding="utf-8"))
rows = []
for x in r["per_mint"]:
    rows.append(
        "<tr><td class='mono'>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class='mono'>{}</td></tr>".format(
            x["mint"], x["status"] + ("*" if x["hit_candidate"] else ""), x["trades"],
            x["missing_price_trades"], ",".join(x["quotes"]),
            "" if x["first_usd_price"] is None else f"{x['first_usd_price']:.3g}",
            "" if x["max_usd_price"] is None else f"{x['max_usd_price']:.3g}",
            "" if x["ath_multiple_usd"] is None else f"{x['ath_multiple_usd']:.2f}x",
            "|".join(x["reasons"]),
        )
    )
rows = "\n".join(rows)

appendix = f"""
<h1 style="page-break-before:always">Anhang – Alle 424 Mints, Methode M2</h1>
<p class="small">Aus <code>mh02-mints.csv</code> und <code>mh02-ergebnis.json</code>. Status * = hit_candidate (≥11x trotz Lücken). Preise in USD. Alle 424 Mints sind im 18-Sekunden-Beispiel NICHT_VERIFIED oder NO_HIT.</p>
<table class="compact"><thead><tr><th>Mint</th><th>Status</th><th>Trades</th><th>Preis fehlt</th><th>Quote</th><th>Einstieg USD</th><th>Max USD</th><th>Multiple</th><th>Gründe</th></tr></thead><tbody>
{rows}
</tbody></table>
"""

html = f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><title>MH-02 – Berechnungslogik final prüfen</title>
<style>
@page {{ size: A4; margin: 2cm 1.6cm; }}
body {{ font-family: "DejaVu Sans", Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #111; }}
h1 {{ font-size: 17pt; margin-top: 1.2em; border-bottom: 2px solid #333; padding-bottom: 4px; }}
h2 {{ font-size: 13pt; margin-top: 1.4em; color: #1a3d6d; }}
h3 {{ font-size: 11.5pt; }}
table {{ border-collapse: collapse; width: 100%; margin: 0.6em 0 1em; font-size: 9.5pt; }}
th, td {{ border: 1px solid #999; padding: 3px 5px; text-align: left; vertical-align: top; }}
th {{ background: #e8edf3; }}
code {{ font-family: "DejaVu Sans Mono", monospace; font-size: 8.6pt; background: #f2f2f2; }}
table.compact {{ font-size: 6.9pt; }}
table.compact th, table.compact td {{ padding: 1.5px 3px; }}
.mono {{ font-family: "DejaVu Sans Mono", monospace; font-size: 6.3pt; word-break: break-all; }}
.small {{ font-size: 8.5pt; color: #444; }}
tr {{ break-inside: avoid; }}
</style></head><body>
<p class="small">MH-02 · Prüfbericht · 2026-12-23 · aufbauend auf MH-01</p>
{body.replace('<h1>MH-02 – Berechnungslogik final prüfen (Shrine, Solana)</h1>', '')}
{appendix}
</body></html>"""
open(os.path.join(HERE, "MH-02-PRUEFBERICHT.html"), "w", encoding="utf-8").write(html)
print("HTML_OK", len(html))
