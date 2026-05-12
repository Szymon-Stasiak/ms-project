from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
from lxml import etree

from src.config import Podmiot

TNS = "http://jpk.mf.gov.pl/wzor/2016/03/09/03092/"
ETD = "http://crd.gov.pl/xml/schematy/dziedzinowe/mf/2016/01/25/eD/DefinicjeTypy/"
KCK = "http://crd.gov.pl/xml/schematy/dziedzinowe/mf/2013/05/23/eD/KodyCECHKRAJOW/"
XSI = "http://www.w3.org/2001/XMLSchema-instance"

NSMAP = {
    None: TNS,
    "etd": ETD,
    "kck": KCK,
    "xsi": XSI,
}


def _fmt_kwota(val) -> str:
    return f"{Decimal(str(val)):.2f}"


def generate_jpk_wb(
    podmiot: Podmiot,
    numer_rachunku: str,
    data_od: str,
    data_do: str,
    saldo_poczatkowe: Decimal,
    saldo_koncowe: Decimal,
    kod_waluty: str,
    kod_urzedu: str,
    wiersze: pd.DataFrame,
    output_path: Path,
) -> Path:
    jpk = etree.Element("{%s}JPK" % TNS, nsmap=NSMAP)

    _add_naglowek(jpk, data_od, data_do, kod_waluty, kod_urzedu)
    _add_podmiot(jpk, podmiot)
    _add_numer_rachunku(jpk, numer_rachunku)
    _add_salda(jpk, saldo_poczatkowe, saldo_koncowe)

    suma_obciazen = Decimal("0")
    suma_uznan = Decimal("0")
    liczba_wierszy = 0

    for _, row in wiersze.iterrows():
        liczba_wierszy += 1
        kwota = Decimal(str(row["kwota_operacji"]))
        if kwota < 0:
            suma_obciazen += abs(kwota)
        else:
            suma_uznan += kwota
        _add_wiersz(jpk, liczba_wierszy, row)

    _add_ctrl(jpk, liczba_wierszy, suma_obciazen, suma_uznan)

    tree = etree.ElementTree(jpk)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(
        str(output_path),
        xml_declaration=True,
        encoding="UTF-8",
        pretty_print=True,
    )
    return output_path


def _add_naglowek(
    parent: etree._Element,
    data_od: str,
    data_do: str,
    kod_waluty: str,
    kod_urzedu: str,
) -> None:
    naglowek = etree.SubElement(parent, "{%s}Naglowek" % TNS)

    kod_form = etree.SubElement(naglowek, "{%s}KodFormularza" % TNS)
    kod_form.text = "JPK_WB"
    kod_form.set("kodSystemowy", "JPK_WB (1)")
    kod_form.set("wersjaSchemy", "1-0")

    wariant = etree.SubElement(naglowek, "{%s}WariantFormularza" % TNS)
    wariant.text = "1"

    cel = etree.SubElement(naglowek, "{%s}CelZlozenia" % TNS)
    cel.text = "1"

    data_wytw = etree.SubElement(naglowek, "{%s}DataWytworzeniaJPK" % TNS)
    data_wytw.text = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    el_od = etree.SubElement(naglowek, "{%s}DataOd" % TNS)
    el_od.text = data_od

    el_do = etree.SubElement(naglowek, "{%s}DataDo" % TNS)
    el_do.text = data_do

    waluta = etree.SubElement(naglowek, "{%s}DomyslnyKodWaluty" % TNS)
    waluta.text = kod_waluty

    urzad = etree.SubElement(naglowek, "{%s}KodUrzedu" % TNS)
    urzad.text = kod_urzedu


def _add_podmiot(parent: etree._Element, podmiot: Podmiot) -> None:
    podmiot1 = etree.SubElement(parent, "{%s}Podmiot1" % TNS)

    ident = etree.SubElement(podmiot1, "{%s}IdentyfikatorPodmiotu" % TNS)
    nip = etree.SubElement(ident, "{%s}NIP" % ETD)
    nip.text = podmiot.nip
    nazwa = etree.SubElement(ident, "{%s}PelnaNazwa" % ETD)
    nazwa.text = podmiot.pelna_nazwa
    regon = etree.SubElement(ident, "{%s}REGON" % ETD)
    regon.text = podmiot.regon

    adres = etree.SubElement(podmiot1, "{%s}AdresPodmiotu" % TNS)
    fields = [
        ("{%s}KodKraju" % ETD, podmiot.kod_kraju),
        ("{%s}Wojewodztwo" % ETD, podmiot.wojewodztwo),
        ("{%s}Powiat" % ETD, podmiot.powiat),
        ("{%s}Gmina" % ETD, podmiot.gmina),
        ("{%s}Ulica" % ETD, podmiot.ulica),
        ("{%s}NrDomu" % ETD, podmiot.nr_domu),
        ("{%s}NrLokalu" % ETD, podmiot.nr_lokalu),
        ("{%s}Miejscowosc" % ETD, podmiot.miejscowosc),
        ("{%s}KodPocztowy" % ETD, podmiot.kod_pocztowy),
        ("{%s}Poczta" % ETD, podmiot.poczta),
    ]
    for tag, val in fields:
        if val:
            el = etree.SubElement(adres, tag)
            el.text = val


def _add_numer_rachunku(parent: etree._Element, numer: str) -> None:
    el = etree.SubElement(parent, "{%s}NumerRachunku" % TNS)
    el.text = numer


def _add_salda(
    parent: etree._Element,
    saldo_poczatkowe: Decimal,
    saldo_koncowe: Decimal,
) -> None:
    salda = etree.SubElement(parent, "{%s}Salda" % TNS)

    sp = etree.SubElement(salda, "{%s}SaldoPoczatkowe" % TNS)
    sp.text = _fmt_kwota(saldo_poczatkowe)

    sk = etree.SubElement(salda, "{%s}SaldoKoncowe" % TNS)
    sk.text = _fmt_kwota(saldo_koncowe)


def _add_wiersz(
    parent: etree._Element,
    numer: int,
    row: pd.Series,
) -> None:
    wiersz = etree.SubElement(parent, "{%s}WyciagWiersz" % TNS)
    wiersz.set("typ", "G")

    nw = etree.SubElement(wiersz, "{%s}NumerWiersza" % TNS)
    nw.text = str(numer)

    do = etree.SubElement(wiersz, "{%s}DataOperacji" % TNS)
    do.text = str(row["data_operacji"])

    np_ = etree.SubElement(wiersz, "{%s}NazwaPodmiotu" % TNS)
    np_.text = str(row["nazwa_podmiotu"])

    oo = etree.SubElement(wiersz, "{%s}OpisOperacji" % TNS)
    oo.text = str(row["opis_operacji"])

    ko = etree.SubElement(wiersz, "{%s}KwotaOperacji" % TNS)
    ko.text = _fmt_kwota(row["kwota_operacji"])

    so = etree.SubElement(wiersz, "{%s}SaldoOperacji" % TNS)
    so.text = _fmt_kwota(row["saldo_operacji"])


def _add_ctrl(
    parent: etree._Element,
    liczba_wierszy: int,
    suma_obciazen: Decimal,
    suma_uznan: Decimal,
) -> None:
    ctrl = etree.SubElement(parent, "{%s}WyciagCtrl" % TNS)

    lw = etree.SubElement(ctrl, "{%s}LiczbaWierszy" % TNS)
    lw.text = str(liczba_wierszy)

    sob = etree.SubElement(ctrl, "{%s}SumaObciazen" % TNS)
    sob.text = _fmt_kwota(suma_obciazen)

    suz = etree.SubElement(ctrl, "{%s}SumaUznan" % TNS)
    suz.text = _fmt_kwota(suma_uznan)
