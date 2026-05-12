# JPK_WB - System transformacji danych bankowych

System ETL przetwarzający dane z wyciągów bankowych (pliki TSV) do formatu XML zgodnego ze schematem JPK_WB(1) Ministerstwa Finansów.

## Wymagania

- Python 3.12+
- Docker (opcjonalnie)

## Instalacja

```bash
pip install -r requirements.txt
```

## Struktura plików wejściowych

System oczekuje dwóch plików w formacie TSV (Tab Delimited):

### Plik nagłówkowy (np. `data/headers/wyciag_01.tsv`)

| Kolumna | Opis | Przykład |
|---------|------|----------|
| numer_rachunku | Numer IBAN rachunku | PL61109010140000071219812874 |
| data_od | Data początkowa okresu (YYYY-MM-DD) | 2024-01-01 |
| data_do | Data końcowa okresu (YYYY-MM-DD) | 2024-01-31 |
| saldo_poczatkowe | Saldo na początek okresu | 10000.00 |
| saldo_koncowe | Saldo na koniec okresu | 12350.00 |
| kod_waluty | Kod waluty ISO-4217 | PLN |
| kod_urzedu | 4-cyfrowy kod urzędu skarbowego | 1471 |

### Plik transakcyjny (np. `data/transactions/transakcje_01.tsv`)

| Kolumna | Opis | Przykład |
|---------|------|----------|
| numer_rachunku | Numer IBAN (łącznik z nagłówkiem) | PL61109010140000071219812874 |
| id_transakcji | Unikalny identyfikator transakcji | TRX-2024-001 |
| data_operacji | Data operacji (YYYY-MM-DD) | 2024-01-05 |
| nazwa_podmiotu | Nazwa kontrahenta (max 256 znaków) | Klient ABC Sp. z o.o. |
| opis_operacji | Tytuł przelewu (max 256 znaków) | Zapłata za fakturę FV/2024/001 |
| kwota_operacji | Kwota (dodatnia = wpływ, ujemna = wypłata) | 5000.00 |
| saldo_operacji | Saldo po operacji | 15000.00 |

### Plik podmiotu (np. `data/podmiot.json`)

Dane identyfikujące podmiot składający JPK (NIP, REGON, adres). Przykład w `data/podmiot.json`.

## Użycie

### 1. Import danych do bazy DuckDB

```bash
python3 -m src.main import \
  --header data/headers/wyciag_01.tsv \
  --transactions data/transactions/transakcje_01.tsv \
  --podmiot data/podmiot.json
```

Podczas importu system automatycznie:
- Waliduje formaty dat, kwot i numerów IBAN
- Sprawdza spójność salda: `saldo_początkowe + suma_operacji = saldo_końcowe`
- Blokuje import duplikatów (po `id_transakcji`)
- Loguje błędy do tabeli `import_log`
- Stosuje tryb **Atomic Import** - jeden błąd odrzuca cały wyciąg

### 2. Podgląd zaimportowanych wyciągów

```bash
python3 -m src.main list
```

### 3. Eksport do XML JPK_WB

```bash
# Eksport wszystkich wyciągów
python3 -m src.main export --podmiot data/podmiot.json

# Eksport konkretnego wyciągu (po ID)
python3 -m src.main export --id 1 --podmiot data/podmiot.json

# Eksport do wskazanego katalogu
python3 -m src.main export --podmiot data/podmiot.json --output wyniki/
```

Pliki XML trafiają domyślnie do katalogu `output/`.

## Docker

```bash
# Import
docker-compose run jpk-wb import \
  --header data/headers/wyciag_01.tsv \
  --transactions data/transactions/transakcje_01.tsv \
  --podmiot data/podmiot.json

# Lista
docker-compose run jpk-wb list

# Eksport
docker-compose run jpk-wb export --podmiot data/podmiot.json
```

## Struktura projektu

```
src/
  config.py      - konfiguracja podmiotu (NIP, adres, REGON)
  database.py    - warstwa DuckDB (tabele, CRUD, logowanie)
  parser.py      - parser plików TSV + walidacja danych
  exporter.py    - generowanie XML zgodnego z JPK_WB(1) XSD
  main.py        - CLI (komendy: import, export, list)
data/
  headers/       - pliki nagłówkowe TSV
  transactions/  - pliki transakcyjne TSV
  podmiot.json   - dane podmiotu
output/          - wygenerowane pliki XML
```

## Przykład wygenerowanego XML

Fragment pliku `JPK_WB_PL61...874_2024-01-01_2024-01-31.xml`:

```xml
<?xml version='1.0' encoding='UTF-8'?>
<JPK xmlns="http://jpk.mf.gov.pl/wzor/2016/03/09/03092/">
  <Naglowek>
    <KodFormularza kodSystemowy="JPK_WB (1)" wersjaSchemy="1-0">JPK_WB</KodFormularza>
    <WariantFormularza>1</WariantFormularza>
    <CelZlozenia>1</CelZlozenia>
    ...
  </Naglowek>
  <Podmiot1>...</Podmiot1>
  <NumerRachunku>PL61109010140000071219812874</NumerRachunku>
  <Salda>
    <SaldoPoczatkowe>10000.00</SaldoPoczatkowe>
    <SaldoKoncowe>12350.00</SaldoKoncowe>
  </Salda>
  <WyciagWiersz typ="G">
    <NumerWiersza>1</NumerWiersza>
    <DataOperacji>2024-01-05</DataOperacji>
    <NazwaPodmiotu>Klient ABC Sp. z o.o.</NazwaPodmiotu>
    <OpisOperacji>Zapłata za fakturę FV/2024/001</OpisOperacji>
    <KwotaOperacji>5000.00</KwotaOperacji>
    <SaldoOperacji>15000.00</SaldoOperacji>
  </WyciagWiersz>
  ...
  <WyciagCtrl>
    <LiczbaWierszy>7</LiczbaWierszy>
    <SumaObciazen>8850.00</SumaObciazen>
    <SumaUznan>11200.00</SumaUznan>
  </WyciagCtrl>
</JPK>
```
