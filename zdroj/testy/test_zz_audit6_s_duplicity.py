"""Audit 6 S: hledání duplicit jmen (Správa → Možné duplicity) bylo kvadratické – 1300 lidí = 840 000 porovnání
s editační vzdáleností (40–90 s). Volá ho každé otevření Správy, „Nejsou stejní“ i sloučení osob (pak UI čeká,
než se seznam znovu načte) a POST /api/sprava_sdileni ho počítá pod zámkem databáze (blokoval i přejmenování).
Nově kandidáti přes společné „vypuštěné“ řetězce + ověření původní funkcí – výsledek musí být stejný."""
import random
import time

import numpy as np

from conftest import N, DATA, osoba
from popisky import duplicity as D


def _postaru(jm, ignorovat=frozenset()):
    """Původní algoritmus (každý s každým) – vzor pro porovnání."""
    pary = []
    for i in range(len(jm)):
        for j in range(i + 1, len(jm)):
            duvod = D._podobne(jm[i][1], jm[j][1])
            if duvod and tuple(sorted((jm[i][0], jm[j][0]))) not in ignorovat:
                pary.append((jm[i], jm[j], duvod))
    return pary


def _ponovu(jm, ignorovat=frozenset()):
    pary = []
    for i, j in D._kandidati([D.klic_jmena(x[1]) for x in jm]):
        duvod = D._podobne(jm[i][1], jm[j][1])
        if duvod and tuple(sorted((jm[i][0], jm[j][0]))) not in ignorovat:
            pary.append((jm[i], jm[j], duvod))
    return pary


def _jmena(n, seed):
    rnd = random.Random(seed)
    krestni = ["Jan", "Jana", "Petr", "Pavel", "Lukáš", "Tomáš", "Ondřej", "Eva", "Ája", "Li", "Jiří", "Jiri", "Marek"]
    prijmeni = ["Novák", "Nováková", "Svoboda", "Dvořák", "Černý", "Kaboň", "O", "Wu", "Procházka", "Kučera",
                "Babiš", "Babis", "Horák", "Němec", "Pokorný", "Marek", "Fiala", "Šťastný-Veselý"]
    out = set()
    while len(out) < n:
        j = f"{rnd.choice(krestni)} {rnd.choice(prijmeni)}"
        r = rnd.random()
        if r < 0.2:                                        # překlep: záměna / vypuštění / vložení / prohození
            p = rnd.randrange(len(j))
            op = rnd.randrange(4)
            j = (j[:p] + rnd.choice("aeiouxyzáé") + j[p + 1:] if op == 0 else j[:p] + j[p + 1:] if op == 1
                 else j[:p] + rnd.choice("aeiouxyz") + j[p:] if op == 2 else j[:p] + j[p + 1:p + 2] + j[p:p + 1] + j[p + 2:])
        elif r < 0.3:
            j = " ".join(reversed(j.split()))                # Babiš Andrej
        elif r < 0.35:
            j = j.upper()
        elif r < 0.4:
            j = f"{j} {rnd.randrange(100)}"
        elif r < 0.45:
            j = j[:rnd.randrange(1, 6)]                      # krátká jména (bez překlepu, jen „stejne“)
        if j.strip():
            out.add(j)
    return sorted({N.normalizuj(j): j for j in out}.items())


def test_stejne_dvojice_jako_kazdy_s_kazdym():
    for seed in range(6):
        jm = _jmena(450, seed)
        ign = frozenset(tuple(sorted((jm[k][0], jm[k + 1][0]))) for k in range(0, 40, 3))
        stare, nove = _postaru(jm, ign), _ponovu(jm, ign)
        assert stare == nove, (seed, len(stare), len(nove))
        assert any(d == "preklep" for *_x, d in stare) and any(d == "stejne" for *_x, d in stare)


def test_hranicni_delky_a_vzdalenosti():
    jm = sorted({N.normalizuj(j): j for j in [
        "Abcdefg Hi", "Abcdefg Hj", "Abcdefg", "Abcdefh", "abcdefgh", "abcdefgx", "abcdefxy", "abcdexyz",
        "Abcdefghijk", "Abcdefghixy", "Abcdefghij", "Abcdefghijkl", "abcdefghijxy", "abcdefghxyz",
        "Anna Bob", "Bob Anna", "Ann", "Ann", "A", "B", "Ab", "Ba", "Šárka Ňůňová", "Sarka Nunova",
        "Jan Novák", "Jan Novak", "Jana Nováková", "Jan Nováček", "Jan  Novák  ml.", "Jan Novák ml"]}.items())
    assert _postaru(jm) == _ponovu(jm)


def test_najdi_1300_lidi_rychle():
    for k in range(31):
        radky = "".join(f"{i + 1};Hrac{k:02d}x{i:02d} Prijmeni{k:02d}x{i:02d}\n" for i in range(42))
        (N.SOUPISKY / f"Klub{k:02d}.csv").write_text(radky, encoding="utf-8")
    (N.SOUPISKY / "Klub99.csv").write_text("1;Hrac00x01 Prijmeni00x0l\n2;Prijmeni00x02 Hrac00x02\n", encoding="utf-8")
    t = time.perf_counter()
    r = D.najdi(set())
    cas = time.perf_counter() - t
    assert cas < 5, cas                                     # dřív ~40 s (na Macu i víc)
    dv = {(x["a"], x["b"]) for x in r}
    assert ("Hrac00x01 Prijmeni00x01", "Hrac00x01 Prijmeni00x0l") in dv
    assert any(x["duvod"] == "stejne" and "Hrac00x02 Prijmeni00x02" in (x["a"], x["b"]) for x in r)


def test_otisky_jen_pro_dvojice_a_mezipamet_ostatnich_zustane():
    """_tvare počítá otisky jen lidí z dvojic; výsledek pro ně je stejný jako z celé databáze
    a mezipaměť otisků ostatních se nesmaže."""
    from popisky.databaze import Databaze, CACHE_SOUBOR, _nacti_npz
    from popisky.tvare import TvarovyModel
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    osoba("Joe Bidden", "Politici", DATA / "biden.jpg")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    db = Databaze()
    m = TvarovyModel()
    db.reference_embeddingy(m)                              # první běh fotky případně zmenší (ZMENSOVAT_FOTKY)
    CACHE_SOUBOR.unlink()
    db = Databaze()
    cele, _p = db.reference_embeddingy(m)                   # otisky ze stejných (už zmenšených) souborů
    pred = {k for k, *_x in _nacti_npz(CACHE_SOUBOR)[0]}
    CACHE_SOUBOR.unlink()
    db.reference_embeddingy(m, jen={"barack obama"})        # jen Obama – do mezipaměti se přidá, nic nezmizí
    cast, _p = Databaze().reference_embeddingy(m, jen={"joe biden", "joe bidden"})
    po = {k for k, *_x in _nacti_npz(CACHE_SOUBOR)[0]}
    assert po == pred
    assert set(cast) == {"joe biden", "joe bidden"}
    for k in cast:
        assert np.allclose(cast[k], cele[k])
    r = D.najdi(set())
    assert len(r) == 1 and {r[0]["a"], r[0]["b"]} == {"Joe Biden", "Joe Bidden"} and r[0]["tvare"] >= 0.99


def test_podobna_jmena_stejne():
    jm = _jmena(400, 7)
    for k, j in jm[:60]:
        stare = [x for kk, x in jm if kk != k and D._podobne(j, x)][:5]
        assert D.podobna_jmena(j, db=type("Db", (), {"osoby": {kk: type("O", (), {"jmeno": x})() for kk, x in jm}})()) == stare
