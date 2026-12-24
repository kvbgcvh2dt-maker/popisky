"""Audit 7 P (24. 12. 2026): databáze vše všude zapisuje a propisuje – sdílení s kolegy.
Změny, které program dělá sám (Kontrola, výběr obličeje, jazykové podoby jmen), se musí rozeslat kolegům
a nesmí se od nich vrátit."""
import base64
from conftest import N, DATA, akce
from popisky import spravci as SP, opravy as O, sprava as S, kontrola as K
from popisky.databaze import Databaze, cti_info
from popisky.zpracovani import Popisovac
from test_26_spravci_opravy import svet, _prepni, _sync  # noqa: F401  (fixture)
from test_88_audit_oprav import Api


def _spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    _sync()


def _kontrola_fotky(*jmena):
    return [f for f in S.fotky_osoby("Joe Biden") if f.startswith("kontrola-")] if not jmena else \
        {j: [f for f in S.fotky_osoby(j) if f.startswith("kontrola-")] for j in jmena}


def test_oprava_urceni_v_kontrole_nevrati_cizi_tvar_od_kolegu(svet):
    """Fotograf v Kontrole omylem určí tvář jako Bidena (fotka tváře se přidá k Bidenovi), synchronizace ji rozešle,
    a pak určení opraví. Fotka tváře u Bidena musí zmizet u mě i u kolegů – jinak se mi od nich vrátí
    a z Bidena se stane „magnet“ na cizí obličej."""
    _spravce(svet)
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "k1.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    v = p.zpracuj(N.VSTUP / "k1.jpg", znovu=True); p.zavri()
    i = max(K.detail(v["id"])["subjekty"], key=lambda s: s["b"][2] * s["b"][3] if s.get("tvar", True) else 0)["i"]
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert _kontrola_fotky(), "Kontrola k Bidenovi fotku tváře nepřidala (příprava testu)"
    _sync()                                            # fotka tváře je v repozitáři
    _prepni("lukas", "eva"); _sync()
    assert _kontrola_fotky(), "Eva fotku tváře nedostala (příprava testu)"
    _prepni("eva", "lukas")
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Andrej Babis"}])    # oprava: je to Babiš
    assert not _kontrola_fotky(), "u mě zůstala cizí fotka tváře"
    _sync(); _sync()
    assert not _kontrola_fotky(), "cizí fotka tváře se mi vrátila od kolegů"
    _prepni("lukas", "eva"); _sync()
    assert not _kontrola_fotky(), "u kolegy zůstala cizí fotka tváře u Bidena"


def test_vybrany_oblicej_nevrati_fotku_s_vice_obliceji(svet):
    """Fotka osoby se dvěma obličeji (už rozeslaná kolegům) – fotograf vybere obličej. Původní fotka se dvěma
    obličeji se nesmí vrátit od kolegů a u kolegů má zůstat jen vybraný obličej."""
    _spravce(svet)
    S.pridej_fotku("Joe Biden", "dva.jpg", (DATA / "two_people.jpg").read_bytes())
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert "dva.jpg" in S.fotky_osoby("Joe Biden"), S.fotky_osoby("Joe Biden")
    _prepni("eva", "lukas")
    api = Api()
    try:
        tv = api("/api/sprava", {"op": "tvare_fotky", "jmeno": "Joe Biden", "soubor": "dva.jpg"})["tvare"]
        assert len(tv) == 2, tv
        api("/api/sprava", {"op": "vyber_tvar", "jmeno": "Joe Biden", "soubor": "dva.jpg", "box": tv[0]["box"]})
    finally:
        api.stop()

    def vice_obliceju():
        return [f for f in S.fotky_osoby("Joe Biden") if len(S.tvare_na_fotce(jmeno="Joe Biden", soubor=f)) > 1]
    assert not vice_obliceju()
    _sync(); _sync()
    assert not vice_obliceju(), f"fotka se dvěma obličeji se vrátila od kolegů: {S.fotky_osoby('Joe Biden')}"
    _prepni("lukas", "eva"); _sync()
    assert not vice_obliceju(), f"u kolegy zůstala fotka se dvěma obličeji: {S.fotky_osoby('Joe Biden')}"


def test_jazykova_podoba_jmena_dorazi_ke_kolegum(svet):
    """Okno osoby: jméno v jiném jazyce (maďarsky „Babiš Andrej“). Oprava podoby jména a její smazání
    se musí projevit i u kolegů, kteří už starou podobu mají (sloučení dat jen doplňuje prázdná pole)."""
    _spravce(svet)
    api = Api()
    try:
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Andrej Babis",
                            "data": {"jmeno": "Andrej Babis", "skupina": "Politici", "jmena": {"hu": "Babis Andrej", "sk": "Andrej Babiš"}}})
        api.stop(); _sync()
        _prepni("lukas", "eva"); _sync()
        assert cti_info(S._slozka_osoby("Andrej Babis"))["jmena"].get("hu") == "Babis Andrej"
        _prepni("eva", "lukas")
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Andrej Babis",
                            "data": {"jmeno": "Andrej Babis", "skupina": "Politici", "jmena": {"hu": "Babiš Andrej", "sk": ""}}})
        api.stop(); _sync()
        _prepni("lukas", "eva"); _sync()
        j = cti_info(S._slozka_osoby("Andrej Babis"))["jmena"]
        assert j.get("hu") == "Babiš Andrej", f"oprava maďarské podoby jména u kolegy chybí: {j}"
        assert "sk" not in j, f"smazaná slovenská podoba jména u kolegy zůstala: {j}"
        _sync()
        assert cti_info(S._slozka_osoby("Andrej Babis"))["jmena"].get("hu") == "Babiš Andrej"
    finally:
        api.stop()


def test_vracene_uceni_smaze_naucenou_tvar_i_u_kolegu(svet):
    """Učení z popsaných fotek se naučí tvář pod jménem z popisku, synchronizace výřez rozešle. Fotograf pak
    v PM jméno v popisku opraví a Učení to dřívější naučení vrátí – naučená tvář musí zmizet i u kolegů
    (jinak u nich zůstane cizí obličej pod jménem, „magnet“ na špatné popisky)."""
    import shutil
    from popisky.zpracovani import naucit
    from popisky.metadata import ExifTool
    from popisky.databaze import vyrezy_osoby, normalizuj
    _spravce(svet)
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "u1.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); p.zpracuj(N.VSTUP / "u1.jpg", znovu=True); p.zavri()
    et = ExifTool(); et.zapis(N.VSTUP / "u1.jpg", popisek="Na snímku Joe Biden."); et.zavri()   # omyl v popisku
    naucit(hlaseni=lambda *_: None)
    pred = {f.stem for f in vyrezy_osoby(normalizuj("Joe Biden"), "plus")}
    assert pred, "Učení se tvář pod jménem z popisku nenaučilo (příprava testu)"
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert pred & {f.stem for f in vyrezy_osoby(normalizuj("Joe Biden"), "plus")}, "Eva naučenou tvář nedostala (příprava)"
    _prepni("eva", "lukas")
    et = ExifTool(); et.zapis(N.VSTUP / "u1.jpg", popisek="Na snímku Andrej Babis."); et.zavri()   # oprava v PM
    naucit(hlaseni=lambda *_: None)
    assert not pred & {f.stem for f in vyrezy_osoby(normalizuj("Joe Biden"), "plus")}, "u mě naučení nezmizelo"
    _sync()
    _prepni("lukas", "eva"); _sync()
    zbylo = pred & {f.stem for f in vyrezy_osoby(normalizuj("Joe Biden"), "plus")}
    assert not zbylo, f"u kolegy zůstala vrácená naučená tvář pod jménem Joe Biden: {zbylo}"


def test_moje_novejsi_uprava_ceka_na_schvaleni_a_stara_oprava_ji_neprepise(svet):
    """Kolega (není správce) změní funkci osoby – vznikne návrh pro správce. Při každé další synchronizaci
    se opravy správce provádějí znovu (data kolegů mohou nést staré hodnoty); starší oprava téže osoby
    a téhož pole nesmí kolegovi jeho novější změnu tiše vrátit (jako už to platí u zkratky / sportu klubu)."""
    _spravce(svet)
    api = Api()
    try:
        api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Andrej Babis",
                            "data": {"jmeno": "Andrej Babis", "skupina": "Politici", "popis": "poslanec", "jazyk": "cs"}})
        api.stop(); _sync()
        _prepni("lukas", "eva"); _sync()
        assert Databaze().osoba("Andrej Babis").popisy.get("cs") == "poslanec"
        r = api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Andrej Babis",
                                "data": {"jmeno": "Andrej Babis", "skupina": "Politici", "popis": "premiér", "jazyk": "cs"}})
        assert r.get("sdileni") == "navrh", r
        api.stop(); _sync()
        _prepni("eva", "lukas")
        S.pridej_fotku("Joe Biden", "nova.jpg", (DATA / "obama2.jpg").read_bytes())   # kolegovi přibudou data
        _sync()
        _prepni("lukas", "eva"); _sync()
        assert Databaze().osoba("Andrej Babis").popisy.get("cs") == "premiér", \
            f"stará oprava přepsala novější změnu kolegy: {Databaze().osoba('Andrej Babis').popisy}"
    finally:
        api.stop()


def test_vratit_import_po_synchronizaci_smaze_hrace_i_u_kolegu(svet):
    """„Přidat fotky podle názvů“ založí nové hráče, synchronizace je mezitím rozešle a fotograf pak klikne
    Vrátit. Hráči musí zmizet i u kolegů (jinak tam zůstanou navždy)."""
    _spravce(svet)
    S.vytvor_klub("HC Alfa", "Hokej")
    api = Api()
    try:
        r = api("/api/sprava", {"op": "zaloz_z_importu", "osoby": [{"jmeno": "Karel Omyl", "klub": "HC Alfa", "cislo": "33"}]})
        assert r["zalozeno"] == ["Karel Omyl"], r
        S.pridej_fotku("Karel Omyl", "33_Karel_Omyl.jpg", (DATA / "obama_small.jpg").read_bytes())
        api.stop(); _sync()
        _prepni("lukas", "eva"); _sync()
        assert Databaze().osoba("Karel Omyl"), "Eva hráče nedostala (příprava)"
        _prepni("eva", "lukas")
        r = api("/api/sprava", {"op": "zrus_zalozene", "jmena": ["Karel Omyl"]})
        assert r["smazano"] == 1, r
        api.stop(); _sync()
        _prepni("lukas", "eva"); _sync()
        assert not Databaze().osoba("Karel Omyl"), "vrácený import u kolegy zůstal"
    finally:
        api.stop()


def test_dve_upravy_tehoz_pole_ve_stejne_vterine_plati_posledni(svet):
    """Správce upraví funkci dvakrát rychle po sobě (stejná vteřina v čase opravy). U kolegy i při opakovaném
    provedení oprav (po každé synchronizaci) musí platit ta pozdější – dřív rozhodovalo náhodné id opravy."""
    import itertools, types
    from popisky import opravy as OP
    _spravce(svet)
    import time as _time
    import pytest
    mp = pytest.MonkeyPatch()
    mp.setattr(OP, "time", types.SimpleNamespace(strftime=lambda f, *a: "2026-12-24T12:00:00", time=_time.time))
    ids = itertools.chain(["ffff000000000000", "0000ffff00000000"], (f"{i:016x}" for i in itertools.count(1)))
    import types
    mp.setattr(OP, "secrets", types.SimpleNamespace(token_hex=lambda n=8: next(ids)))   # pozdější má „menší“ id
    api = Api()
    try:
        for f in ("poslanec", "premiér"):
            api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Andrej Babis",
                                "data": {"jmeno": "Andrej Babis", "skupina": "Politici", "popis": f, "jazyk": "cs"}})
        api.stop()
        mp.undo()
        assert Databaze().osoba("Andrej Babis").popisy.get("cs") == "premiér"
        _sync()
        _prepni("lukas", "eva"); _sync(); _sync()
        assert Databaze().osoba("Andrej Babis").popisy.get("cs") == "premiér", Databaze().osoba("Andrej Babis").popisy
    finally:
        mp.undo()
        api.stop()


def test_prestup_a_hned_vratit_ve_stejne_vterine(svet):
    """Přestup a hned Vrátit (toast) ve stejné vteřině: u kolegů platí nejnovější přestup hráče – při stejném čase
    dřív rozhodlo náhodné id a hráč mohl u kolegů zůstat v novém klubu."""
    import itertools, types, time as _time
    import pytest
    from popisky import prestupy as PRm
    _spravce(svet)
    S.vytvor_klub("HC Alfa", "Hokej"); S.vytvor_klub("HC Beta", "Hokej")
    S.uloz_osobu(None, {"jmeno": "Jan Novak", "skupina": "Hokej", "klub": "HC Alfa", "cislo": "10"})
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert Databaze().osoba("Jan Novak").klub == "HC Alfa"
    _prepni("eva", "lukas")
    mp = pytest.MonkeyPatch()
    ids = iter(["ffff000000000000", "0000ffff00000000"])
    mp.setattr(PRm, "time", types.SimpleNamespace(strftime=lambda f, *a: "2026-12-24T12:00:00" if not a else _time.strftime(f, *a),
                                                  time=_time.time, localtime=_time.localtime, mktime=_time.mktime, strptime=_time.strptime))
    mp.setattr(PRm, "secrets", types.SimpleNamespace(token_hex=lambda n=8: next(ids)))
    api = Api()
    try:
        r = api("/api/sprava", {"op": "prestup", "osoby": [{"jmeno": "Jan Novak", "klub": "HC Beta", "cislo": "7"}]})
        api("/api/sprava", {"op": "prestup", "osoby": r["puvodni"]})          # Vrátit
    finally:
        mp.undo(); api.stop()
    assert Databaze().osoba("Jan Novak").klub == "HC Alfa"
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    o = Databaze().osoba("Jan Novak")
    assert o.klub == "HC Alfa" and o.cislo == "10", (o.klub, o.cislo)
