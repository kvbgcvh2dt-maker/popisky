"""Audit 6 S: odezva správy databáze (přejmenování, hromadné úpravy, přestupy) a soubory pro PM na pozadí.
– uloz_osobu četla celou databázi (1300 složek s fotkami) jen kvůli klubu osoby → Databaze(tvare=False);
– obnov_cr (3 s po každé změně, pod zámkem databáze) srovnávala kódy PM ~70× místo jednou."""
import time

from conftest import N, DATA, osoba
from popisky import kody, pm, sprava as S
from popisky.databaze import Databaze


def _kluby(n_klubu=8, hracu=30, trenery=True, krok=3):
    z = pm.nacti_zkratky()
    kd = kody.nacti()
    tvar = (DATA / "obama_small.jpg").read_bytes()
    for k in range(n_klubu):
        klub = f"FC Klub{k:02d}"
        sport = "Fotbal" if k % 2 == 0 else "Hokej"
        (N.SOUPISKY / f"{klub}.csv").write_text(
            "".join(f"{i + 1};Hrac{k:02d}x{i:02d} Prijmeni{k:02d}\n" for i in range(hracu)), encoding="utf-8")
        for i in range(0, hracu, krok):
            d = N.TVARE / sport / f"Hrac{k:02d}x{i:02d} Prijmeni{k:02d}"
            d.mkdir(parents=True, exist_ok=True)
            (d / "0.jpg").write_bytes(tvar)
        z[klub] = chr(ord("a") + k)
        if trenery:
            kd[klub] = {"pripona": f" ({klub})", "osoby": [
                {"kod": f"{z[klub]}T", "cislo": "", "jmeno": f"Trener Klubu{k:02d}", "post": "trenér", "pm": f"trenér Trener Klubu{k:02d}"},
                {"kod": f"{z[klub]}5", "cislo": "5", "jmeno": f"Hrac{k:02d}x04 Prijmeni{k:02d}", "post": "", "pm": ""},
                # hráč s číslem v kódech, ale v soupisce jiného klubu (přestup) a hráč bez soupisky
                {"kod": f"{z[klub]}9", "cislo": "9", "jmeno": f"Hrac{(k + 1) % n_klubu:02d}x01 Prijmeni{(k + 1) % n_klubu:02d}", "post": "", "pm": ""},
                {"kod": f"{z[klub]}77", "cislo": "77", "jmeno": f"Bez Soupisky{k:02d}", "post": "", "pm": ""}]}
    # stejný hráč ve dvou soupiskách (klub + reprezentace)
    (N.SOUPISKY / "Reprezentace.csv").write_text("10;Hrac00x02 Prijmeni00\n11;Hrac03x05 Prijmeni03\n", encoding="utf-8")
    pm.uloz_zkratky(z)
    kody.uloz(kd)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", popis="prezident", strana="D")


def test_databaze_bez_tvari_ma_stejny_klub_a_cislo():
    _kluby()
    plna, lehka = Databaze(), Databaze(tvare=False)
    for k, o in plna.osoby.items():
        if o.klub or k in lehka.osoby:
            ol = lehka.osoby[k]
            assert (ol.klub, ol.cislo, ol.kod) == (o.klub, o.cislo, o.kod), (k, o.klub, ol.klub)
    assert set(lehka.osoby) <= set(plna.osoby) and lehka.soupisky == plna.soupisky
    assert "joe biden" not in lehka.osoby


def test_hromadna_uprava_a_prestup_rychle():
    _kluby(n_klubu=30, hracu=42, krok=1)            # ~1300 osob se složkou
    jm = [f"Hrac03x{i:02d} Prijmeni03" for i in range(20)]
    t = time.perf_counter()
    r = S.hromadne(jm, {"skupina": "Fotbal B"})
    cas = time.perf_counter() - t
    assert r["upraveno"] == 20 and not r["chyby"], r
    assert all(Databaze().osoba(j).skupina == "Fotbal B" for j in jm)
    assert cas < 20 * 0.04, cas                     # dřív ~85 ms na osobu (1300 osob), teď ~15 ms
    # přestup do jiného klubu: číslo, kód a skupina podle nového klubu jako dřív
    S.uloz_osobu("Hrac05x07 Prijmeni05", {"klub": "FC Klub06", "cislo": "91"}, cast=("klub", "cislo"))
    o = Databaze().osoba("Hrac05x07 Prijmeni05")
    assert (o.klub, o.cislo, o.kod) == ("FC Klub06", "91", "g91")


def test_obnov_cr_srovnava_kody_jednou(monkeypatch):
    _kluby()
    a = N.Akce(nazev="Zapas", popisek="x", format_jmena="{jmeno}", tymy=[("FC Klub00", ""), ("FC Klub01", "")])
    N.uloz_akci(a, N.AKCE / "Zapas.txt")
    vzor = {}
    # vzor: stejné soubory, jaké zapíše export_kodu volaný samostatně (se srovnáním)
    pm.obnov_cr()
    for f in sorted(pm.CR_SLOZKA.rglob("*.txt")):
        vzor[str(f.relative_to(pm.CR_SLOZKA))] = f.read_text(encoding="utf-8")
    kl = f"FC Klub{0:02d}"
    assert any("Trener Klubu00" in t for t in vzor.values()) and "_Aktuální zápas – code replacements.txt" in vzor
    jednotlive = pm.export_kodu([(kl, "a")], slozka=N.KOREN / "export", ulozit_zkratky=False)
    assert jednotlive.read_text(encoding="utf-8") == vzor[f"Kluby/{kl} – code replacements.txt"]
    puv, volani = kody.srovnej, []

    def pocitej():
        volani.append(1)
        return puv()
    monkeypatch.setattr(kody, "srovnej", pocitej)
    for f in pm.CR_SLOZKA.rglob("*.txt"):
        f.unlink()
    zmeny = N.ZMENY_DB["n"]
    pm.obnov_cr()
    assert len(volani) <= 2, len(volani)            # dřív 2× u každého souboru (~20 souborů → ~40×)
    assert N.ZMENY_DB["n"] == zmeny                 # audit 8 R: zápis souborů CR (bez změny kódů) není změna dat pro synchronizaci
    po = {str(f.relative_to(pm.CR_SLOZKA)): f.read_text(encoding="utf-8") for f in sorted(pm.CR_SLOZKA.rglob("*.txt"))}
    assert po == vzor
    # přejmenování hráče se do kódů PM i souborů CR promítne hned po obnově
    monkeypatch.setattr(kody, "srovnej", puv)
    S.uloz_osobu("Hrac00x04 Prijmeni00", {"jmeno": "Hrac00x04 Prejmenovany"}, cast=["jmeno"])
    pm.obnov_cr()
    t = (pm.CR_SLOZKA / "Kluby" / f"{kl} – code replacements.txt").read_text(encoding="utf-8")
    assert "a5\tHrac00x04 Prejmenovany (FC Klub00)\tFC Klub00" in t and "Prijmeni00 (FC Klub00)\tFC Klub00\n" in t     # audit 8 Z: přípona klubu i u hráčů ze soupisky
    assert N._HLOUBKA.n == 0


def test_prehled_puvod_vyrezy_titulni():
    """prehled bez relative_to a zbytečných stat(): původ fotek (od kolegů), naučené výřezy a titulní fotka stejně."""
    from popisky import synchronizace as Y
    from popisky.databaze import slozka_vyrezu
    a = osoba("Anna Moje", "Politici", DATA / "obama.jpg")
    b = osoba("Bara Cizi", "Politici", DATA / "biden.jpg")
    c = osoba("Cyril Obe", "Politici", DATA / "obama.jpg", DATA / "biden.jpg")
    osoba("Dan Bez", "Politici", DATA / "obama.jpg")
    Y._cizi_pridej([str((b / "0.jpg").relative_to(N.DATABAZE)), str((c / "1.jpg").relative_to(N.DATABAZE)),
                    "tvare/Politici/Nikdo/0.jpg"])
    for kl, n in (("anna moje", 2), ("bara cizi", 0)):
        d = slozka_vyrezu(kl) / "plus"
        d.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            (d / f"{i:016x}.jpg").write_bytes(b"x")
    (slozka_vyrezu("cyril obe") / "minus").mkdir(parents=True)
    S.nastav_titulni("Anna Moje", vyrez=f"{1:016x}")
    S.nastav_titulni("Cyril Obe", soubor="1.jpg")
    o = {x["jmeno"]: x for x in S.prehled()["osoby"]}
    assert (o["Anna Moje"]["puvod"], o["Bara Cizi"]["puvod"], o["Cyril Obe"]["puvod"], o["Dan Bez"]["puvod"]) == \
        ("moje", "sdilene", "obe", "moje")
    assert (o["Anna Moje"]["nauceno"], o["Bara Cizi"]["nauceno"], o["Cyril Obe"]["nauceno"], o["Dan Bez"]["nauceno"]) == (2, 0, 0, 0)
    assert (o["Anna Moje"]["foto"], o["Anna Moje"]["vyrez"]) == ("", f"{1:016x}")
    assert (o["Cyril Obe"]["foto"], o["Cyril Obe"]["vyrez"]) == ("1.jpg", "")
    assert (o["Dan Bez"]["foto"], o["Dan Bez"]["vyrez"]) == ("0.jpg", "")


def test_prehled_1300_osob_rychle():
    _kluby(n_klubu=30, hracu=42, krok=1)
    S.prehled()
    t = time.perf_counter()
    d = S.prehled()
    cas = time.perf_counter() - t
    assert len(d["osoby"]) >= 1260
    assert cas < 0.6, cas                                    # Linux ~0,15 s (dřív ~0,2 s)
