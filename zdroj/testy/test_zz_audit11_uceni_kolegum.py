"""Audit 11: učení z fotografií od naučení u jednoho fotografa po rozpoznání u kolegy (skutečný model, falešný GitHub)."""
import json
import shutil
import cv2
import pytest
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K, sprava as S, synchronizace as Y
from popisky.databaze import nacti_naucene, vyrezy_osoby
from popisky.zpracovani import Popisovac, naucit
from popisky.metadata import ExifTool
from test_26_spravci_opravy import svet, _prepni, _sync, _lide  # noqa: F401


def _popis(zdroj, nazev, zrcadlo=False):
    a = akce("Sál", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["vše"], prepsat_popisek=True)
    N.VSTUP.mkdir(parents=True, exist_ok=True)
    img = cv2.imread(str(DATA / zdroj))
    f = N.VSTUP / nazev
    cv2.imwrite(str(f), cv2.flip(img, 1) if zrcadlo else img)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return f, p.zpracuj(f, znovu=True)
    finally:
        p.zavri()


def _hlavni(zid):
    return next(i for i, s in enumerate(K.nacti(zid)["subjekty"]) if s.get("hlavni"))


def _pryc(*jmena):
    for j in jmena:
        S.smaz_osoby([j])


def test_urceni_v_kontrole_pozna_i_kolega(svet):
    """Eva v Kontrole určí nového člověka → Petr ho na jiné fotce pozná sám."""
    _pryc("Joe Biden", "Andrej Babis"); _sync()
    _prepni("lukas", "eva"); _sync()
    f, v = _popis("biden.jpg", "e.jpg")
    assert not v["jmena"]
    K.uloz(v["id"], [{"i": _hlavni(v["id"]), "co": "nova", "jmeno": "Karel Zkušební", "data": {"skupina": "Politici"}}])
    _sync()
    _prepni("eva", "petr")
    _f, v = _popis("two_people.jpg", "p0.jpg")
    assert "Karel Zkušební" not in v["jmena"]                  # před synchronizací ho nezná
    _sync()
    assert "Karel Zkušební" in _lide()
    _f, v = _popis("two_people.jpg", "p1.jpg")
    assert "Karel Zkušební" in v["jmena"]


def test_uceni_z_opravy_v_pm_pozna_i_kolega(svet):
    """Učení (Naučit se z těchto fotek) – jméno opravené v Photo Mechanicu → výřez → kolega pozná."""
    _pryc("Andrej Babis", "Joe Biden")
    (N.TVARE / "Politici" / "Karel Zkušební").mkdir(parents=True)
    f, v = _popis("biden.jpg", "l.jpg")
    et = ExifTool(); et.zapis(f, popisek="Na snímku Karel Zkušební."); et.zavri()
    assert naucit(hlaseni=lambda *_: None)["opraveno"] == 1
    assert len(vyrezy_osoby("karel zkušební", "plus")) == 1
    _sync()
    _prepni("lukas", "petr"); _sync()
    assert len(nacti_naucene()["karel zkušební"]["plus"]) == 1
    _f, v = _popis("two_people.jpg", "p.jpg")
    assert "Karel Zkušební" in v["jmena"]


def _omyl_evy(svet):
    """Eva omylem řekne „Není to on“ u správně poznaného Bidena; Petr to dostane."""
    _sync()
    _prepni("lukas", "eva"); _sync()
    _f, v = _popis("biden.jpg", "e.jpg")
    assert v["jmena"] == ["Joe Biden"]
    K.uloz(v["id"], [{"i": _hlavni(v["id"]), "co": "odebrat"}])
    assert len(vyrezy_osoby("joe biden", "minus")) == 1
    _sync()
    return v["id"]


def test_neni_to_on_plati_i_u_kolegy(svet):
    _omyl_evy(svet)
    _prepni("eva", "petr"); _sync()
    assert len(vyrezy_osoby("joe biden", "minus")) == 1
    _f, v = _popis("biden.jpg", "p.jpg")
    assert v["jmena"] != ["Joe Biden"]


def test_opraveny_omyl_se_zrusi_i_u_kolegy(svet):
    """Eva svůj omyl opraví (je to on) → u Petra už „není to on“ nesmí platit."""
    zid = _omyl_evy(svet)
    N_ZAZ = N.ZAZNAMY
    _prepni("eva", "petr"); _sync()
    assert len(vyrezy_osoby("joe biden", "minus")) == 1
    _prepni("petr", "eva")
    assert N_ZAZ.exists()
    K.uloz(zid, [{"i": _hlavni(zid), "co": "osoba", "jmeno": "Joe Biden"}])
    assert not vyrezy_osoby("joe biden", "minus")
    _sync()
    _prepni("eva", "petr"); _sync()
    assert not vyrezy_osoby("joe biden", "minus"), "omyl opravený u Evy u Petra zůstal"
    _f, v = _popis("biden.jpg", "p.jpg")
    assert v["jmena"] == ["Joe Biden"]


def test_omyl_kolegy_opraveny_u_me_se_nevrati(svet):
    """Petr u sebe opraví omyl, který přišel od Evy → další synchronizace ho nesmí přinést zpátky."""
    _omyl_evy(svet)
    _prepni("eva", "petr"); _sync()
    _f, v = _popis("biden.jpg", "p.jpg")
    K.uloz(v["id"], [{"i": _hlavni(v["id"]), "co": "osoba", "jmeno": "Joe Biden"}])
    assert not vyrezy_osoby("joe biden", "minus")
    _sync(); _sync()
    assert not vyrezy_osoby("joe biden", "minus"), "omyl od Evy se po synchronizaci vrátil"


def test_moje_nove_neni_to_on_ma_prednost(svet):
    """Kdo po zrušení omylu sám znovu řekne „Není to on“, tomu to synchronizace nesmaže."""
    zid = _omyl_evy(svet)
    K.uloz(zid, [{"i": _hlavni(zid), "co": "osoba", "jmeno": "Joe Biden"}])
    _sync()
    _prepni("eva", "petr"); _sync()
    _f, v = _popis("biden.jpg", "p.jpg")
    K.uloz(v["id"], [{"i": _hlavni(v["id"]), "co": "odebrat"}])
    assert len(vyrezy_osoby("joe biden", "minus")) == 1
    _sync(); _sync()
    assert len(vyrezy_osoby("joe biden", "minus")) == 1


def test_nesdilena_osoba_se_neuci_kolegum(svet):
    Y.nastav_nesdilet(["Joe Biden"])
    from popisky.databaze import uloz_vyrez
    uloz_vyrez("joe biden", "plus", cv2.resize(cv2.imread(str(DATA / "biden.jpg")), (112, 112)))
    _sync()
    Y.nastav_nesdilet([])                                      # nastavení je místní, Petr ho nemá
    _prepni("lukas", "petr"); _sync()
    assert "Joe Biden" not in _lide() and not vyrezy_osoby("joe biden", "plus")


def test_neplatny_seznam_zrusenych_omylu_nevadi(svet, tmp_path):
    """Poškozený / cizí obsah zrusene_omyly.json se přeskočí, moje vlastní „Není to on“ nikdo nezruší."""
    import zipfile
    from popisky.sdileni import _dhash_souboru, _zrusene_omyly_z_balicku, export_databaze, sloucit
    from popisky.databaze import uloz_vyrez
    f = uloz_vyrez("joe biden", "minus", cv2.resize(cv2.imread(str(DATA / "biden.jpg")), (112, 112)))
    h = format(_dhash_souboru(f), "x")
    zc, _p = export_databaze(cil_slozka=tmp_path, nazev="a.zip")
    for i, obsah in enumerate(["ne json", "[]", '{"Joe Biden": "x"}', '{"Joe Biden": [1, "zz", null]}',
                               json.dumps({"Joe Biden": [h]})]):
        novy = tmp_path / f"b{i}.zip"
        with zipfile.ZipFile(zc) as a, zipfile.ZipFile(novy, "w") as b:
            for n in a.namelist():
                if n != "zrusene_omyly.json":
                    b.writestr(n, a.read(n))
            b.writestr("zrusene_omyly.json", obsah)
        with zipfile.ZipFile(novy) as z:
            assert bool(_zrusene_omyly_z_balicku(z)) == (i == 4)
        sloucit(novy, provest=True)
        assert f.exists()


def test_zapomenuty_omyl_se_zrusi_i_u_kolegy(svet):
    """Databáze → osoba → Naučené: „Zapomenout“ u „Není to on“ platí i u kolegů a přežije přejmenování."""
    _omyl_evy(svet)
    _prepni("eva", "petr"); _sync()
    _prepni("petr", "eva")
    vid = vyrezy_osoby("joe biden", "minus")[0].stem
    S.zapomen_vyrez("Joe Biden", "minus", vid)
    S._prejmenuj_v_naucenych("Joe Biden", "Joe Bidén")
    assert list(S.nacti_zrusene_omyly()) == ["joe bidén"]
    S._prejmenuj_v_naucenych("Joe Bidén", "Joe Biden")
    _sync()
    _prepni("eva", "petr"); _sync()
    assert not vyrezy_osoby("joe biden", "minus")
