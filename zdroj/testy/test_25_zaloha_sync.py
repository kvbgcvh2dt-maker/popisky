"""Záloha a obnova databáze; synchronizace při startu, po změně a při zavření."""
import json, shutil, zipfile
import pytest
from conftest import N, DATA, osoba, akce
from popisky import zaloha as Z, synchronizace as Y, server, sprava as S
from test_19_synchronizace import FalesnyGitHub


def test_zaloha_a_obnova():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", strana="Demokraté")
    S.vytvor_klub("HC Vítkovice Ridera")
    akce("Senát", popisek="X %JMENA%")
    (N.KOREN / "muj_popisek.json").write_text('{"popisek": "Můj %JMENA%"}')
    cil, n = Z.zalohuj()
    assert cil.exists() and n >= 4 and cil.parent == Z.SLOZKA
    with zipfile.ZipFile(cil) as z:
        jm = z.namelist()
    assert any(x.startswith("databaze/tvare/Politici/Barack Obama/") for x in jm)
    assert "akce/Senát.txt" in jm and "nastaveni.txt" in jm and "muj_popisek.json" in jm
    assert not any(".mezipamet" in x for x in jm)
    # něco se pokazí – smažu člověka i akci
    shutil.rmtree(N.TVARE / "Politici"); (N.AKCE / "Senát.txt").unlink()
    pojistka = Z.obnov(cil)
    assert (N.TVARE / "Politici" / "Barack Obama").exists() and (N.AKCE / "Senát.txt").exists()
    assert pojistka.exists() and pojistka != cil                     # pojistka se stavem před obnovou


def test_obnova_odmitne_cizi_a_nebezpecny_zip(tmp_path):
    zly = tmp_path / "zly.zip"
    with zipfile.ZipFile(zly, "w") as z:
        z.writestr(Z.ZNACKA, "{}"); z.writestr("../../venku.txt", "x")
    with pytest.raises(Z.ChybaZalohy):
        Z.obnov(zly)
    cizi = tmp_path / "cizi.zip"
    with zipfile.ZipFile(cizi, "w") as z:
        z.writestr("databaze/x.txt", "x")
    with pytest.raises(Z.ChybaZalohy):
        Z.obnov(cizi)
    zly2 = tmp_path / "zly2.zip"
    with zipfile.ZipFile(zly2, "w") as z:
        z.writestr(Z.ZNACKA, "{}"); z.writestr("program/app.py", "hack")
    with pytest.raises(Z.ChybaZalohy):
        Z.obnov(zly2)
    assert not (N.KOREN.parent / "venku.txt").exists()


def test_automaticka_zaloha_jednou_denne_a_jen_tri():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    assert Z.automaticka_denni() is not None
    assert Z.automaticka_denni() is None                             # dnes už je
    for i in range(5):
        Z.zalohuj(auto=True)
    assert len(list(Z.SLOZKA.glob("auto-*.zip"))) == Z.AUTO_PONECHAT


@pytest.fixture
def gh(monkeypatch):
    g = FalesnyGitHub()
    monkeypatch.setattr(Y, "_pozadavek", g)
    Y.uloz_klic("github_pat_TESTOVACI_KLIC_1234567890")
    N.nastav_hodnotu("SDILENI_REPO", "kolegove/popisky-databaze")
    N.nastav_hodnotu("SDILENI_JMENO", "Lukáš Kaboň")
    yield g
    Y.uloz_klic("")


def test_zmena_se_pozna_a_po_nahrani_zmizi(gh):
    assert not Y.mam_zmeny()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    assert Y.mam_zmeny()
    Y.automaticky(vynutit=True)
    assert not Y.mam_zmeny() and "clenove/Lukáš Kaboň/info.json" in gh.soubory()
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    assert Y.mam_zmeny()


def test_pri_zavreni_nahraje_posledni_zmeny(gh):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    server.sdileni_pri_zavreni(limit=30)
    assert "clenove/Lukáš Kaboň/info.json" in gh.soubory()
    n = len(gh.pozadavky)
    server.sdileni_pri_zavreni(limit=30)                             # bez změn = žádné nahrávání
    assert len(gh.pozadavky) == n


def test_interval_stahovani_15_minut(gh):
    assert Y.je_cas()
    r = Y.automaticky()
    assert not Y.je_cas() and not Y.v_pauze(), (r, Y.nacti_stav().get("chyba"))
    s = Y.nacti_stav(); s["posledni_pokus"] -= 15 * 60 + 91; Y._uloz_stav(s)   # 15 min + nejvyšší náhodný posun (_POSUN až 90 s)
    import time, threading
    st = Y.nacti_stav()
    assert Y.je_cas(), (time.time() - st.get("posledni_pokus", 0), Y._POSUN, Y.v_pauze(), st.get("pauza_do"),
                        Y.nastaveno(), [t.name for t in threading.enumerate()])
