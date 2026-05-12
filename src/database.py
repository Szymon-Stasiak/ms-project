from pathlib import Path
from datetime import datetime
from decimal import Decimal

import duckdb
import pandas as pd


DB_PATH = Path("data/jpk_wb.duckdb")


def get_connection(db_path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(str(db_path))
    _init_schema(conn)
    return conn


def _init_schema(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wyciag_naglowek (
            id INTEGER PRIMARY KEY,
            numer_rachunku VARCHAR NOT NULL,
            data_od DATE NOT NULL,
            data_do DATE NOT NULL,
            saldo_poczatkowe DECIMAL(18,2) NOT NULL,
            saldo_koncowe DECIMAL(18,2) NOT NULL,
            kod_waluty VARCHAR DEFAULT 'PLN',
            kod_urzedu VARCHAR NOT NULL,
            data_importu TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE SEQUENCE IF NOT EXISTS seq_naglowek START 1
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS wyciag_wiersz (
            id INTEGER PRIMARY KEY,
            naglowek_id INTEGER NOT NULL REFERENCES wyciag_naglowek(id),
            numer_wiersza INTEGER NOT NULL,
            data_operacji DATE NOT NULL,
            nazwa_podmiotu VARCHAR NOT NULL,
            opis_operacji VARCHAR NOT NULL,
            kwota_operacji DECIMAL(18,2) NOT NULL,
            saldo_operacji DECIMAL(18,2) NOT NULL,
            id_transakcji VARCHAR NOT NULL,
            UNIQUE(naglowek_id, id_transakcji)
        )
    """)
    conn.execute("""
        CREATE SEQUENCE IF NOT EXISTS seq_wiersz START 1
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS import_log (
            id INTEGER DEFAULT nextval('seq_naglowek'),
            dt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            numer_rachunku VARCHAR,
            status VARCHAR NOT NULL,
            kod_bledu VARCHAR,
            opis_bledu VARCHAR
        )
    """)


def insert_wyciag(
    conn: duckdb.DuckDBPyConnection,
    numer_rachunku: str,
    data_od: str,
    data_do: str,
    saldo_poczatkowe: Decimal,
    saldo_koncowe: Decimal,
    kod_waluty: str,
    kod_urzedu: str,
    wiersze: pd.DataFrame,
) -> int:
    naglowek_id = conn.execute("SELECT nextval('seq_naglowek')").fetchone()[0]

    conn.execute(
        """
        INSERT INTO wyciag_naglowek (id, numer_rachunku, data_od, data_do,
            saldo_poczatkowe, saldo_koncowe, kod_waluty, kod_urzedu)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            naglowek_id,
            numer_rachunku,
            data_od,
            data_do,
            float(saldo_poczatkowe),
            float(saldo_koncowe),
            kod_waluty,
            kod_urzedu,
        ],
    )

    for idx, row in wiersze.iterrows():
        wiersz_id = conn.execute("SELECT nextval('seq_wiersz')").fetchone()[0]
        conn.execute(
            """
            INSERT INTO wyciag_wiersz (id, naglowek_id, numer_wiersza,
                data_operacji, nazwa_podmiotu, opis_operacji,
                kwota_operacji, saldo_operacji, id_transakcji)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                wiersz_id,
                naglowek_id,
                int(row["numer_wiersza"]),
                str(row["data_operacji"]),
                str(row["nazwa_podmiotu"]),
                str(row["opis_operacji"]),
                float(row["kwota_operacji"]),
                float(row["saldo_operacji"]),
                str(row["id_transakcji"]),
            ],
        )

    return naglowek_id


def log_import(
    conn: duckdb.DuckDBPyConnection,
    numer_rachunku: str,
    status: str,
    kod_bledu: str = None,
    opis_bledu: str = None,
) -> None:
    conn.execute(
        """
        INSERT INTO import_log (numer_rachunku, status, kod_bledu, opis_bledu)
        VALUES (?, ?, ?, ?)
        """,
        [numer_rachunku, status, kod_bledu, opis_bledu],
    )


def get_wyciag(conn: duckdb.DuckDBPyConnection, naglowek_id: int) -> dict:
    naglowek = conn.execute(
        "SELECT * FROM wyciag_naglowek WHERE id = ?", [naglowek_id]
    ).fetchdf()
    if naglowek.empty:
        raise ValueError(f"Nie znaleziono wyciagu o id={naglowek_id}")

    wiersze = conn.execute(
        """
        SELECT * FROM wyciag_wiersz
        WHERE naglowek_id = ?
        ORDER BY numer_wiersza
        """,
        [naglowek_id],
    ).fetchdf()

    row = naglowek.iloc[0]
    data_od = str(row["data_od"])[:10]
    data_do = str(row["data_do"])[:10]

    wiersze["data_operacji"] = wiersze["data_operacji"].astype(str).str[:10]

    return {
        "numer_rachunku": row["numer_rachunku"],
        "data_od": data_od,
        "data_do": data_do,
        "saldo_poczatkowe": Decimal(str(row["saldo_poczatkowe"])),
        "saldo_koncowe": Decimal(str(row["saldo_koncowe"])),
        "kod_waluty": row["kod_waluty"],
        "kod_urzedu": row["kod_urzedu"],
        "wiersze": wiersze,
    }


def check_duplicate_transactions(
    conn: duckdb.DuckDBPyConnection,
    numer_rachunku: str,
    id_transakcji_list: list[str],
) -> list[str]:
    if not id_transakcji_list:
        return []
    placeholders = ",".join(["?"] * len(id_transakcji_list))
    result = conn.execute(
        f"""
        SELECT ww.id_transakcji
        FROM wyciag_wiersz ww
        JOIN wyciag_naglowek wn ON ww.naglowek_id = wn.id
        WHERE wn.numer_rachunku = ?
        AND ww.id_transakcji IN ({placeholders})
        """,
        [numer_rachunku] + id_transakcji_list,
    ).fetchdf()
    return result["id_transakcji"].tolist()


def list_wyciagi(conn: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return conn.execute(
        """
        SELECT wn.id, wn.numer_rachunku, wn.data_od, wn.data_do,
               wn.saldo_poczatkowe, wn.saldo_koncowe, wn.kod_waluty,
               COUNT(ww.id) as liczba_wierszy
        FROM wyciag_naglowek wn
        LEFT JOIN wyciag_wiersz ww ON wn.id = ww.naglowek_id
        GROUP BY wn.id, wn.numer_rachunku, wn.data_od, wn.data_do,
                 wn.saldo_poczatkowe, wn.saldo_koncowe, wn.kod_waluty
        ORDER BY wn.id
        """
    ).fetchdf()
