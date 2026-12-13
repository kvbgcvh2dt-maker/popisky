"""Sdílení databáze mezi třemi fotografy: export, slučovací import, konflikty, duplicity, bezpečnost."""
import json, shutil, zipfile
import cv2, numpy as np, pytest
from conftest import N, DATA, DL, osoba, akce, do_vstupu
from popisky import sprava as S, pm
from popisky.sdileni import export_databaze, sloucit, ChybaSdileni
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene
from popisky.metadata import ExifTool

SKLAD = N.KOREN.parent / "sdileni_testy"


def vycisti():
    for d in (N.TVARE, N.SOUPISKY, N.NAUCENE, N.MEZIPAMET, N.AKCE, N.HOTOVO, N.VSTUP):
        shutil.rmtree(d, ignore_errors=True)
    N.vytvor_slozky()


def lide():
    return {o["jmeno"]: o for o in S.prehled()["osoby"]}


def zpracuj(a, f):
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


@pytest.fixture
def tri_fotografove():
    shutil.rmtree(SKLAD, ignore_errors=True); SKLAD.mkdir(parents=True)
    # ---- Lukáš: hokej + politika
    vycisti()
    S.vytvor_klub("HC Vítkovice Ridera"); pm.uloz_zkratky({"HC Vítkovice Ridera": "v"})
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Vítkovice Ridera", "cislo": "17"})
    S.uloz_osobu(None, {"jmeno": "Tomáš Dvořák", "skupina": "Hokej", "klub": "HC Vítkovice Ridera", "cislo": "9"})
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", popis="prezident")
    akce("Hokej sobota", popisek="Hokej %JMENA%")
    lukas, _p = export_databaze(s_akcemi=True, cil_slozka=SKLAD / "lukas")
    # ---- Petr: fotbal + stejný hráč Novák s jiným číslem + Obama s jinou fotkou a stranou
    vycisti()
    S.vytvor_klub("hc vítkovice ridera")                                # jiná velikost písmen = stejný klub
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "hokej", "klub": "hc vítkovice ridera", "cislo": "71"})
    S.uloz_osobu(None, {"jmeno": "Ondřej Roman", "skupina": "hokej", "klub": "hc vítkovice ridera", "cislo": "9"})
    S.vytvor_klub("FC Baník Ostrava"); pm.uloz_zkratky({"FC Baník Ostrava": "b"})
    S.uloz_osobu(None, {"jmeno": "Jiří Kos", "skupina": "Fotbal", "klub": "FC Baník Ostrava", "cislo": "10"})
    osoba("barack obama", "Politika", DATA / "obama2.jpg", DATA / "obama.jpg", popis="prezident USA", strana="Demokraté")
    akce("Hokej sobota", popisek="JINÝ text %JMENA%")
    petr, _p = export_databaze(s_akcemi=True, cil_slozka=SKLAD / "petr")
    # ---- Eva: politika, naučila se Bidena z oprav
    vycisti()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Politici" / "Joe Biden").mkdir(parents=True)
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg")
    zpracuj(a, f)
    et = ExifTool(); et.zapis(N.HOTOVO / "Senát" / f.name, popisek="Na snímku zleva Barack Obama a Joe Biden."); et.zavri()
    naucit(hlaseni=lambda *_: None)
    eva, _p = export_databaze(skupiny=["Politici"], cil_slozka=SKLAD / "eva")
    vycisti()
    return lukas, petr, eva


def test_tri_databaze_se_doplni(tri_fotografove):
    lukas, petr, eva = tri_fotografove
    # Lukáš má svou databázi a přidá si kolegy
    assert sloucit(lukas, provest=True)["nove_osoby"]
    n = sloucit(petr, provest=False)                                    # náhled nic nemění
    assert "Jiří Kos" in n["nove_osoby"] and "Jiří Kos" not in lide()
    r = sloucit(petr, provest=True)
    assert set(r["nove_osoby"]) == {"Ondřej Roman", "Jiří Kos"}
    assert "FC Baník Ostrava" in r["nove_kluby"]
    assert r["nove_fotky"] == 1 and r["duplicitni_fotky"] == 1         # obama.jpg už je, obama2.jpg přibude
    rozdily = " | ".join(r["rozdily"])
    assert "Jan Novák" in rozdily and "17" in rozdily and "71" in rozdily   # jiné číslo -> nahlášeno
    assert "Ondřej Roman" in rozdily                                    # číslo 9 má u Lukáše Dvořák
    assert any("prezident" in x for x in r["rozdily"])                  # jiný popis -> nahlášeno
    o = lide()
    assert o["Jan Novák"]["cislo"] == "17"                              # Lukášova verze zůstala
    assert o["Barack Obama"]["popis"] == "prezident" and o["Barack Obama"]["strana"] == "Demokraté"  # strana doplněna
    assert o["Barack Obama"]["fotek"] == 2 and o["Barack Obama"]["skupina"] == "Politici"
    assert o["Jiří Kos"]["klub"] == "FC Baník Ostrava" and o["Jiří Kos"]["cislo"] == "10"
    assert o["Ondřej Roman"]["klub"] == ""                              # číslo obsazené -> na soupisku nepřidán
    assert pm.nacti_zkratky() == {"HC Vítkovice Ridera": "v", "FC Baník Ostrava": "b"}
    assert sorted(p.stem for p in N.seznam_akci()) == ["Hokej sobota", "Hokej sobota (import)"]
    assert len([p for p in N.SOUPISKY.glob("*.csv")]) == 2              # žádný duplicitní klub
    # Evina politika – naučený Biden
    r = sloucit(eva, provest=True)
    assert "Joe Biden" in r["nove_osoby"] and r["naucene"] >= 1
    # spojená databáze teď pozná Bidena, i když ho Lukáš nikdy nefotil
    a = akce("test", popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "biden.jpg")
    assert zpracuj(a, f)["jmena"] == ["Joe Biden"]


def test_opakovany_import_nic_nezdvoji(tri_fotografove):
    lukas, petr, eva = tri_fotografove
    for b in (lukas, petr, eva):
        sloucit(b, provest=True)
    stav = json.dumps(S.prehled(), sort_keys=True)
    g = {k: len(v["plus"]) for k, v in nacti_naucene().items()}
    for b in (eva, petr, lukas):                                        # znovu, v jiném pořadí
        r = sloucit(b, provest=True)
        assert r["nove_osoby"] == [] and r["nove_fotky"] == 0 and r["novi_hraci"] == 0 and r["naucene"] == 0
    assert json.dumps(S.prehled(), sort_keys=True) == stav
    assert {k: len(v["plus"]) for k, v in nacti_naucene().items()} == g


def test_kruhove_sdileni(tri_fotografove):
    """Lukáš spojí vše, pošle Petrovi; Petr má pak totéž co Lukáš."""
    lukas, petr, eva = tri_fotografove
    for b in (lukas, petr, eva):
        sloucit(b, provest=True)
    spojeno, pocty = export_databaze(cil_slozka=SKLAD / "spojeno")
    u_lukase = {k: (v["fotek"] > 0, v["klub"]) for k, v in lide().items()}
    vycisti()
    sloucit(petr, provest=True)                                        # Petr má jen svoje
    sloucit(spojeno, provest=True)                                     # a přidá Lukášův souhrn
    u_petra = {k: (v["fotek"] > 0, v["klub"]) for k, v in lide().items()}
    assert {k.casefold() for k in u_petra} == {k.casefold() for k in u_lukase}
    assert u_petra["Jan Novák"][1] == "hc vítkovice ridera"            # u Petra zůstává jeho klub i číslo
    assert lide()["Jan Novák"]["cislo"] == "71"


def test_exportuje_jen_vybrane_a_zmensuje_fotky():
    big = cv2.resize(cv2.imread(str(DATA / "obama.jpg")), (6000, 7500))
    d = N.TVARE / "Politici" / "Velký"; d.mkdir(parents=True); cv2.imwrite(str(d / "x.jpg"), big)
    osoba("Joe Biden", "Archiv", DATA / "biden.jpg")
    S.vytvor_klub("A"); S.uloz_osobu(None, {"jmeno": "Hráč", "skupina": "Hokej", "klub": "A", "cislo": "1"})
    cil, pocty = export_databaze(skupiny=["Politici"], kluby=[], cil_slozka=SKLAD)
    with zipfile.ZipFile(cil) as z:
        jm = z.namelist()
        assert any("Velký" in n for n in jm) and not any("Biden" in n for n in jm) and not any("soupisky/" in n for n in jm)
        img = cv2.imdecode(np.frombuffer(z.read("tvare/Politici/Velký/x.jpg"), np.uint8), 1)
        assert max(img.shape[:2]) == 1600
    assert cil.stat().st_size < 2_000_000


@pytest.mark.parametrize("obsah,chyba", [
    ({"../../zlo.txt": b"x", "manifest.json": b'{"format":"popisky-databaze","verze":1}'}, "nebezpečné"),
    ({"/etc/passwd": b"x", "manifest.json": b'{"format":"popisky-databaze","verze":1}'}, "nebezpečné"),
    ({"tvare/a/b/c.jpg": b"x"}, "není databáze"),
    ({"manifest.json": b'{"format":"popisky-databaze","verze":99}'}, "novější"),
    ({"manifest.json": b"nesmysl"}, "není databáze"),
])
def test_skodlive_a_spatne_balicky(obsah, chyba):
    p = SKLAD / "zly.zip"; SKLAD.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p, "w") as z:
        for k, v in obsah.items():
            z.writestr(k, v)
    with pytest.raises(ChybaSdileni, match=chyba):
        sloucit(p, provest=True)
    assert not (N.KOREN.parent.parent / "zlo.txt").exists()


def test_neni_zip():
    p = SKLAD / "x.zip"; SKLAD.mkdir(parents=True, exist_ok=True); p.write_bytes(b"nic")
    with pytest.raises(ChybaSdileni):
        sloucit(p)


def test_poskozena_data_v_balicku_nespadnou():
    SKLAD.mkdir(parents=True, exist_ok=True)
    p = SKLAD / "divny.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": "popisky-databaze", "verze": 1, "model": "yunet-2023mar+sface-2021dec"}))
        z.writestr("tvare/Politici/Pan X/rozbita.jpg", b"\xff\xd8 nesmysl")
        z.writestr("tvare/Politici/Pan X/dobra.jpg", (DATA / "obama_small.jpg").read_bytes())
        z.writestr("naucene.json", json.dumps({"Pan X": {"plus": ["neplatné", "AAAA"], "minus": []}}))
        z.writestr("soupisky/Klub.csv", "nesmysl\n;;;\n5;Hráč 5\n")
        z.writestr("zkratky.json", "{rozbité")
    r = sloucit(p, provest=True)
    assert r["nove_osoby"] == ["Pan X"] and r["nove_fotky"] == 1 and r["novi_hraci"] == 1 and r["naucene"] == 0
