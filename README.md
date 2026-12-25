# MH-02.1 und MH-02 - Originaldateien

Oeffentliches Repository mit den unveraenderten Originaldateien in der urspruenglichen Ordnerstruktur. Kein ZIP.

## Holen

```
git clone https://github.com/momoschka75/mh021-originale.git
cd mh021-originale
```

Aufbau:

- `files/mh02/`: alle Dateien aus MH-02, einschliesslich aller 13 Eintraege von `manifest-mh02.sha256`
- `files/mh-02-1/`: MH-02.1 in der Struktur von `SHA256SUMS.txt` (`scripts/`, `tests/`, `raw/`, Berichte, Ergebnis, CSV)

## Pruefsummen

```
(cd files/mh02 && sha256sum -c manifest-mh02.sha256)
(cd files/mh-02-1 && sha256sum -c SHA256SUMS.txt)
```

## Tests

```
PYTHONDONTWRITEBYTECODE=1 python3 files/mh-02-1/tests/test_mh021.py -v
```

## Lauf reproduzieren

```
PYTHONDONTWRITEBYTECODE=1 python3 files/mh-02-1/scripts/lauf.py
```

Der Lauf schreibt in `files/mh-02-1/ergebnis.json`, `files/mh-02-1/vergleich.csv` und `files/mh-02-1/raw/lauf.txt`. Vorher eine Kopie anlegen, damit die mitgelieferten Soll-Dateien verglichen werden koennen.
