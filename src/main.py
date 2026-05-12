import argparse
import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd

from src.config import Podmiot, load_podmiot, DEFAULT_PODMIOT
from src.database import (
    get_connection,
    insert_wyciag,
    log_import,
    check_duplicate_transactions,
    get_wyciag,
    list_wyciagi,
)
from src.parser import (
    parse_header_file,
    parse_transaction_file,
    validate_header,
    validate_transaction,
    validate_balance,
)
from src.exporter import generate_jpk_wb


def cmd_import(args: argparse.Namespace) -> None:
    header_path = Path(args.header)
    trans_path = Path(args.transactions)
    db_path = Path(args.db) if args.db else None

    podmiot = load_podmiot(Path(args.podmiot)) if args.podmiot else DEFAULT_PODMIOT

    print(f"Wczytywanie naglowka: {header_path}")
    headers_df = parse_header_file(header_path)

    print(f"Wczytywanie transakcji: {trans_path}")
    trans_df = parse_transaction_file(trans_path)

    conn = get_connection(db_path) if db_path else get_connection()

    for _, header_row in headers_df.iterrows():
        numer_rachunku = str(header_row["numer_rachunku"])
        print(f"\n--- Przetwarzanie wyciagu: {numer_rachunku} ---")

        errors = validate_header(header_row)
        if errors:
            for e in errors:
                print(f"  BLAD: {e}")
            log_import(conn, numer_rachunku, "BLAD", "WALIDACJA_NAGLOWKA", "; ".join(errors))
            print("  Import odrzucony (atomic import).")
            continue

        account_trans = trans_df[trans_df["numer_rachunku"] == numer_rachunku].copy()
        if account_trans.empty:
            msg = "Brak transakcji dla tego rachunku"
            print(f"  BLAD: {msg}")
            log_import(conn, numer_rachunku, "BLAD", "BRAK_TRANSAKCJI", msg)
            continue

        all_errors = []
        for idx, (_, t_row) in enumerate(account_trans.iterrows(), 1):
            all_errors.extend(validate_transaction(t_row, idx))

        if all_errors:
            for e in all_errors:
                print(f"  BLAD: {e}")
            log_import(conn, numer_rachunku, "BLAD", "WALIDACJA_TRANSAKCJI", "; ".join(all_errors))
            print("  Import odrzucony (atomic import).")
            continue

        saldo_poczatkowe = Decimal(str(header_row["saldo_poczatkowe"]))
        saldo_koncowe = Decimal(str(header_row["saldo_koncowe"]))

        balance_errors = validate_balance(saldo_poczatkowe, saldo_koncowe, account_trans)
        if balance_errors:
            for e in balance_errors:
                print(f"  BLAD: {e}")
            log_import(conn, numer_rachunku, "BLAD", "KONTROLA_SALDA", "; ".join(balance_errors))
            print("  Import odrzucony (atomic import).")
            continue

        ids = account_trans["id_transakcji"].tolist()
        dupes = check_duplicate_transactions(conn, numer_rachunku, ids)
        if dupes:
            msg = f"Duplikaty transakcji: {dupes}"
            print(f"  BLAD: {msg}")
            log_import(conn, numer_rachunku, "BLAD", "DUPLIKAT", msg)
            print("  Import odrzucony (atomic import).")
            continue

        account_trans = account_trans.reset_index(drop=True)
        account_trans["numer_wiersza"] = range(1, len(account_trans) + 1)

        naglowek_id = insert_wyciag(
            conn,
            numer_rachunku,
            str(header_row["data_od"]),
            str(header_row["data_do"]),
            saldo_poczatkowe,
            saldo_koncowe,
            str(header_row["kod_waluty"]),
            str(header_row["kod_urzedu"]),
            account_trans,
        )
        log_import(conn, numer_rachunku, "OK")
        print(f"  Import OK, naglowek_id={naglowek_id}, wierszy={len(account_trans)}")

    conn.close()
    print("\nImport zakonczony.")


def cmd_export(args: argparse.Namespace) -> None:
    db_path = Path(args.db) if args.db else None
    conn = get_connection(db_path) if db_path else get_connection()

    podmiot = load_podmiot(Path(args.podmiot)) if args.podmiot else DEFAULT_PODMIOT

    if args.id:
        ids = [int(args.id)]
    else:
        df = list_wyciagi(conn)
        if df.empty:
            print("Brak wyciagów w bazie.")
            conn.close()
            return
        ids = df["id"].tolist()

    for naglowek_id in ids:
        data = get_wyciag(conn, naglowek_id)
        output_dir = Path(args.output) if args.output else Path("output")

        filename = f"JPK_WB_{data['numer_rachunku']}_{data['data_od']}_{data['data_do']}.xml"
        output_path = output_dir / filename

        result = generate_jpk_wb(
            podmiot=podmiot,
            numer_rachunku=data["numer_rachunku"],
            data_od=data["data_od"],
            data_do=data["data_do"],
            saldo_poczatkowe=data["saldo_poczatkowe"],
            saldo_koncowe=data["saldo_koncowe"],
            kod_waluty=data["kod_waluty"],
            kod_urzedu=data["kod_urzedu"],
            wiersze=data["wiersze"],
            output_path=output_path,
        )
        print(f"Wygenerowano: {result}")

    conn.close()


def cmd_list(args: argparse.Namespace) -> None:
    db_path = Path(args.db) if args.db else None
    conn = get_connection(db_path) if db_path else get_connection()
    df = list_wyciagi(conn)
    if df.empty:
        print("Brak wyciagów w bazie.")
    else:
        print(df.to_string(index=False))
    conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="JPK_WB - System transformacji danych bankowych"
    )
    subparsers = parser.add_subparsers(dest="command", help="Dostepne komendy")

    p_import = subparsers.add_parser("import", help="Importuj dane z plikow CSV/TSV")
    p_import.add_argument("--header", required=True, help="Sciezka do pliku naglowkowego (TSV)")
    p_import.add_argument("--transactions", required=True, help="Sciezka do pliku transakcji (TSV)")
    p_import.add_argument("--podmiot", help="Sciezka do pliku JSON z danymi podmiotu")
    p_import.add_argument("--db", help="Sciezka do pliku bazy DuckDB")

    p_export = subparsers.add_parser("export", help="Eksportuj do XML JPK_WB")
    p_export.add_argument("--id", help="ID wyciagu do eksportu (domyslnie: wszystkie)")
    p_export.add_argument("--podmiot", help="Sciezka do pliku JSON z danymi podmiotu")
    p_export.add_argument("--output", help="Katalog wyjsciowy (domyslnie: output/)")
    p_export.add_argument("--db", help="Sciezka do pliku bazy DuckDB")

    p_list = subparsers.add_parser("list", help="Wyswietl zaimportowane wyciagi")
    p_list.add_argument("--db", help="Sciezka do pliku bazy DuckDB")

    args = parser.parse_args()

    if args.command == "import":
        cmd_import(args)
    elif args.command == "export":
        cmd_export(args)
    elif args.command == "list":
        cmd_list(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
