"""Audit B3: naučené tváře (výřezy plus/minus) ve sdílení – propagace, zapomenutí, limit, jiný model, jazyky, přestupy."""
import json, shutil
import cv2
import numpy as np
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, prestupy as PR, sdileni as SD
from popisky.databaze import uloz_vyrez, vyrezy_osoby, nacti_naucene, cti_info
from test_26_spravci_opravy import svet, _prepni, _sync, _lide  # noqa: F401


def _spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))


def _vyrez(soubor, posun=0):
    img = cv2.imread(str(DATA / soubor))
    h, w = img.shape[:2]
    s = min(h, w) - posun
    return cv2.resize(img[posun:posun + s, posun:posun + s], (112, 112))


def _nauc(jmeno, *vyrezy, typ="plus"):
    k = N.normalizuj(jmeno)
    for v in vyrezy:
        uloz_vyrez(k, typ, v)
    S._prepocitej_naucene(k)


def _stav_naucenych(jmeno):
    k = N.normalizuj(jmeno)
    return len(vyrezy_osoby(k, "plus")), len(nacti_naucene().get(k, {}).get("plus", []))


def test_spatne_naucena_tvar_a_zapomenuti(svet):
    g = svet
    _spravce(g); _sync()
    _prepni("lukas", "eva"); _sync()
    _nauc("Joe Biden", _vyrez("biden.jpg"), _vyrez("obama.jpg"))      # Eva se omylem naučí Obamu jako Bidena
    _sync()
    _prepni("eva", "petr"); _sync()
    assert _stav_naucenych("Joe Biden") == (2, 2)
    _prepni("petr", "lukas"); _sync()
    assert _stav_naucenych("Joe Biden") == (2, 2)
    # správce chybnou tvář zapomene (stejně jako server op=zapomen_vyrez)
    k = N.normalizuj("Joe Biden")
    p = next(f for f in vyrezy_osoby(k, "plus") if SD._stejne(SD._dhash_souboru(f), SD._dhash_bajtu(cv2.imencode(".jpg", _vyrez("obama.jpg"))[1].tobytes())))
    h = SD._dhash_souboru(p)
    S.zapomen_vyrez("Joe Biden", "plus", p.stem)
    assert O.zaznamenej("smazat_tvar", {"jmeno": "Joe Biden", "dhash": format(h, "x")}) == "oprava"
    _sync()
    assert _stav_naucenych("Joe Biden") == (1, 1)
    _prepni("lukas", "petr"); _sync(); _sync()
    assert _stav_naucenych("Joe Biden") == (1, 1), "u Petra chybná naučená tvář zůstala"
    _prepni("petr", "eva"); _sync(); _sync()
    assert _stav_naucenych("Joe Biden") == (1, 1), "u Evy (autorky) chybná naučená tvář zůstala"


def test_limit_naucenych_vymeni_vlastni_za_cizi(svet):
    """MAX_NAUCENYCH: po sloučení se ořezávají nejstarší podle mtime – převzaté výřezy jsou „nejnovější“."""
    g = svet
    _sync()
    _prepni("lukas", "eva"); _sync()
    N.nastav_hodnotu("MAX_NAUCENYCH", 2)
    _nauc("Joe Biden", _vyrez("obama.jpg", 0), _vyrez("obama.jpg", 20))
    eva_vlastni = {f.name for f in vyrezy_osoby("joe biden", "plus")}
    _sync()
    _prepni("eva", "lukas")
    N.nastav_hodnotu("MAX_NAUCENYCH", 2)
    _nauc("Joe Biden", _vyrez("biden.jpg", 0), _vyrez("biden.jpg", 20))
    luk_vlastni = {f.name for f in vyrezy_osoby("joe biden", "plus")}
    _sync()
    ted = {f.name for f in vyrezy_osoby("joe biden", "plus")}
    print("Lukáš vlastní", luk_vlastni, "teď", ted)
    _prepni("lukas", "petr"); N.nastav_hodnotu("MAX_NAUCENYCH", 2); _sync()
    petr = {f.name for f in vyrezy_osoby("joe biden", "plus")}
    print("Petr dostal", petr)
    assert luk_vlastni <= ted, "vlastní naučené tváře Lukáše byly po sloučení smazány (limit) a nahrazeny cizími"


def test_upravena_funkce_na_macu_se_nerozesle(svet):
    g = svet
    S.uloz_osobu("Joe Biden", {"popisy": {"cs": "prezident USA"}}, cast=["popisy"])
    _spravce(g); _sync()
    _prepni("lukas", "eva"); _sync()
    assert cti_info(S._slozka_osoby("Joe Biden"))["popisy"].get("cs") == "prezident USA"
    _prepni("eva", "lukas")
    # B6: úpravu zaznamenává server (/api/sprava uloz_osobu, hromadne, presun_funkce) – sprava.uloz_osobu je
    # nízkoúrovňová funkce, kterou volají i opravy od správců (tam se nic znovu zaznamenat nesmí). Test proto
    # dělá totéž co server: snímek údajů → úprava → zaznamenání rozdílu.
    pred = O.snimek_udaju(["Joe Biden"])
    S.uloz_osobu("Joe Biden", {"popisy": {"cs": "bývalý prezident USA"}}, cast=["popisy"])   # oprava funkce v Databázi
    assert O.zaznamenej_upravy(pred) == "oprava"
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    f = cti_info(S._slozka_osoby("Joe Biden"))["popisy"].get("cs")
    print("Eva má funkci:", f, "historie:", [h["popis"] for h in O.prehled()["historie"]])
    assert f == "bývalý prezident USA", "oprava funkce správcem se kolegům nepropsala"


def test_jazyky_funkci_se_nemichaji(svet):
    S.uloz_osobu("Joe Biden", {"popisy": {"cs": "prezident USA"}}, cast=["popisy"])
    _sync()
    _prepni("lukas", "eva"); N.nastav_hodnotu("JAZYK_POPISKU", "en")
    S.uloz_osobu(None, {"jmeno": "Robert Fico", "skupina": "Politici", "popis": "Prime Minister of Slovakia", "jazyk": "en"})
    shutil.copy(DATA / "obama2.jpg", S._slozka_osoby("Robert Fico") / "a.jpg")
    _sync()
    _prepni("eva", "petr"); _sync()
    i_b = cti_info(S._slozka_osoby("Joe Biden")); i_f = cti_info(S._slozka_osoby("Robert Fico"))
    print(i_b, i_f)
    assert i_b["popisy"] == {"cs": "prezident USA"}
    assert i_f["popisy"] == {"en": "Prime Minister of Slovakia"}


def test_jiny_model_otisky_nemichat(svet, monkeypatch):
    _sync()
    _prepni("lukas", "eva")
    _nauc("Joe Biden", _vyrez("biden.jpg"))
    real = SD._model_id
    monkeypatch.setattr(SD, "_model_id", lambda: "edgeface-test")       # Eva má jiný model
    # naučené pro „jiný model“ podvrhneme jako vektor jiné délky (512)
    g = nacti_naucene(); g["joe biden"]["plus"] = [np.ones(512, np.float32) / 22.6]
    from popisky.databaze import uloz_naucene; uloz_naucene(g)
    _sync()
    monkeypatch.setattr(SD, "_model_id", real)
    _prepni("eva", "petr"); _sync()
    g = nacti_naucene()
    delky = {len(e) for e in g.get("joe biden", {}).get("plus", [])}
    print("délky otisků u Petra:", delky, _stav_naucenych("Joe Biden"))
    assert delky and 512 not in delky


class _Cas:
    def __init__(self, t): self.t = t
    def strftime(self, f, *a): return self.t
    def __getattr__(self, k):
        import time; return getattr(time, k)


@pytest.mark.parametrize("cas_eva,cas_petr", [("2026-12-20T10:00:00", "2026-12-20T10:00:00"),
                                             ("2026-12-20T10:00:00", "2026-12-20T09:00:00")])
def test_soubezny_prestup_dvou_kolegu(svet, monkeypatch, cas_eva, cas_petr):
    S.vytvor_klub("HC Domácí"); S.vytvor_klub("HC Hosté"); S.vytvor_klub("HC Třetí")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    S.uloz_osobu(None, {"jmeno": "Karel Obsazený", "skupina": "Hokej", "klub": "HC Třetí", "cislo": "17"})
    _sync()
    for kdo in ("eva", "petr"):
        _prepni("lukas", kdo); _sync(); _prepni(kdo, "lukas")
    _prepni("lukas", "eva")
    monkeypatch.setattr(PR, "time", _Cas(cas_eva))
    S.uloz_osobu("Jan Novák", {"klub": "HC Hosté", "cislo": ""}, cast=["klub", "cislo"])
    _sync()
    _prepni("eva", "petr")
    monkeypatch.setattr(PR, "time", _Cas(cas_petr))      # Petr (hodiny mu jdou pozadu / stejná vteřina) – číslo 17 v HC Třetí obsazené
    S.uloz_osobu("Jan Novák", {"klub": "HC Třetí", "cislo": "18"}, cast=["klub", "cislo"])
    _sync(); _sync()
    vysl = {}
    def kde():
        return sorted((kl, c) for kl in S._kluby() for c, j, p in S._cti_soupisku(kl) if j == "Jan Novák")
    vysl["petr"] = kde()
    _prepni("petr", "eva"); _sync(); _sync(); vysl["eva"] = kde()
    _prepni("eva", "lukas"); _sync(); _sync(); vysl["lukas"] = kde()
    print(cas_eva, cas_petr, vysl)
    assert vysl["petr"] == vysl["eva"] == vysl["lukas"], vysl
