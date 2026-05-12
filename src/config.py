import json
from pathlib import Path
from dataclasses import dataclass


@dataclass
class Podmiot:
    nip: str
    pelna_nazwa: str
    regon: str
    kod_kraju: str
    wojewodztwo: str
    powiat: str
    gmina: str
    ulica: str
    nr_domu: str
    nr_lokalu: str
    miejscowosc: str
    kod_pocztowy: str
    poczta: str


def load_podmiot(path: Path) -> Podmiot:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return Podmiot(**d)


DEFAULT_PODMIOT = Podmiot(
    nip="1234567890",
    pelna_nazwa="Firma Testowa Sp. z o.o.",
    regon="123456789",
    kod_kraju="PL",
    wojewodztwo="mazowieckie",
    powiat="Warszawa",
    gmina="Warszawa",
    ulica="Marszalkowska",
    nr_domu="1",
    nr_lokalu="10",
    miejscowosc="Warszawa",
    kod_pocztowy="00-001",
    poczta="Warszawa",
)
