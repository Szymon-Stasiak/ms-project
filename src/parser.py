import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd


HEADER_COLUMNS = [
    "numer_rachunku",
    "data_od",
    "data_do",
    "saldo_poczatkowe",
    "saldo_koncowe",
    "kod_waluty",
    "kod_urzedu",
]

TRANSACTION_COLUMNS = [
    "numer_rachunku",
    "id_transakcji",
    "data_operacji",
    "nazwa_podmiotu",
    "opis_operacji",
    "kwota_operacji",
    "saldo_operacji",
]

IBAN_PATTERN = re.compile(r"^[A-Z]{2}[0-9]{2}[0-9A-Z]{10,30}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_header_file(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t", dtype=str, encoding="utf-8")
    missing = set(HEADER_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Brak kolumn w pliku naglowkowym: {missing}")
    return df[HEADER_COLUMNS]


def parse_transaction_file(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t", dtype=str, encoding="utf-8")
    missing = set(TRANSACTION_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Brak kolumn w pliku transakcyjnym: {missing}")
    return df[TRANSACTION_COLUMNS]


def validate_header(row: pd.Series) -> list[str]:
    errors = []

    if not IBAN_PATTERN.match(str(row["numer_rachunku"])):
        errors.append(f"Niepoprawny numer IBAN: {row['numer_rachunku']}")

    for date_field in ["data_od", "data_do"]:
        val = str(row[date_field])
        if not DATE_PATTERN.match(val):
            errors.append(f"Niepoprawny format daty {date_field}: {val} (oczekiwany YYYY-MM-DD)")

    for kwota_field in ["saldo_poczatkowe", "saldo_koncowe"]:
        try:
            Decimal(str(row[kwota_field]))
        except (InvalidOperation, ValueError):
            errors.append(f"Niepoprawna kwota {kwota_field}: {row[kwota_field]}")

    kod_waluty = str(row["kod_waluty"]).strip()
    if len(kod_waluty) != 3 or not kod_waluty.isalpha():
        errors.append(f"Niepoprawny kod waluty: {kod_waluty}")

    kod_urzedu = str(row["kod_urzedu"]).strip()
    if not re.match(r"^\d{4}$", kod_urzedu):
        errors.append(f"Niepoprawny kod urzedu (oczekiwane 4 cyfry): {kod_urzedu}")

    return errors


def validate_transaction(row: pd.Series, row_num: int) -> list[str]:
    errors = []

    val = str(row["data_operacji"])
    if not DATE_PATTERN.match(val):
        errors.append(f"Wiersz {row_num}: niepoprawny format daty: {val}")

    nazwa = str(row["nazwa_podmiotu"]).strip()
    if not nazwa or len(nazwa) > 256:
        errors.append(f"Wiersz {row_num}: nazwa podmiotu pusta lub >256 znakow")

    opis = str(row["opis_operacji"]).strip()
    if not opis or len(opis) > 256:
        errors.append(f"Wiersz {row_num}: opis operacji pusty lub >256 znakow")

    for kwota_field in ["kwota_operacji", "saldo_operacji"]:
        try:
            Decimal(str(row[kwota_field]))
        except (InvalidOperation, ValueError):
            errors.append(f"Wiersz {row_num}: niepoprawna kwota {kwota_field}: {row[kwota_field]}")

    id_t = str(row["id_transakcji"]).strip()
    if not id_t:
        errors.append(f"Wiersz {row_num}: brak id_transakcji")

    return errors


def validate_balance(
    saldo_poczatkowe: Decimal,
    saldo_koncowe: Decimal,
    wiersze: pd.DataFrame,
) -> list[str]:
    suma = Decimal("0")
    for _, row in wiersze.iterrows():
        suma += Decimal(str(row["kwota_operacji"]))

    expected = saldo_poczatkowe + suma
    if expected != saldo_koncowe:
        return [
            f"Kontrola salda nieudana: "
            f"saldo_poczatkowe({saldo_poczatkowe}) + suma_operacji({suma}) "
            f"= {expected}, oczekiwane saldo_koncowe = {saldo_koncowe}"
        ]
    return []
