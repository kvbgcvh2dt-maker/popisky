"""Audit 2 C – popisovací řetězec a Kontrola: pořadí zleva, kopie, učení, hromadné akce, souběh se zápisem."""
import json
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from conftest import N, DATA, osoba, akce
from popisky import kontrola as K
from popisky.zpracovani import Popisovac, emb_kod


def _otisk(model, f):
    img = cv2.imread(str(f), cv2.IMREAD_REDUCED_COLOR_2)
    return max(model.najdi(img), key=lambda t: t["box"][2])["emb"]


def _prazdna(jm, w=1800, h=1200):
    p = N.VSTUP / jm
    cv2.imwrite(str(p), np.full((h, w, 3), 128, np.uint8))
    return p


# ---------------------------------------------------------------- pořadí zleva
def test_zleva_velka_tvar_u_okraje_je_prvni(monkeypatch):
    """Velká tvář u levého okraje a menší tvář hned vedle ní: popisek „(zleva) A a B“.
    Pořadí se bralo podle středu odhadnuté postavy – u kraje snímku oříznuté jen zleva – takže
    menší soused vpravo vyšel „vlevo“ a jména se v popisku prohodila."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _prazdna("dva.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        eo, eb = _otisk(p.model, DATA / "obama.jpg"), _otisk(p.model, DATA / "biden.jpg")
        tvare = [{"box": (0.0, 100.0, 130.0, 170.0), "emb": eo, "skore": 0.95, "overeno": True},
                 {"box": (131.0, 150.0, 60.0, 80.0), "emb": eb, "skore": 0.95, "overeno": True}]
        monkeypatch.setattr(p.model, "najdi", lambda img, **kw: [dict(t) for t in tvare])
        v = p.zpracuj(f, znovu=True)
    finally:
        p.zavri()
    assert v["jmena"] == ["Barack Obama", "Joe Biden"], v["jmena"]
    assert v["popisek"] == "Na snímku (zleva) Barack Obama a Joe Biden.", v["popisek"]


def test_zleva_kontrola_stary_zaznam_podle_tvare():
    """Kontrola sestavuje popisek ze záznamu – pořadí musí jít podle polohy tváře (b), ne podle „x“ postavy."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _prazdna("dva2.jpg")
    zid = "a" * 20
    z = {"v": 3, "m": "sface-2021dec", "cesta": str(f), "soubor": f.name, "akce": "Senát", "sablona": "[[Na snímku %JMENA%.]]",
         "nahrady": {}, "popisek": "Na snímku (zleva) Joe Biden a Barack Obama.", "jmena_text": "(zleva) Joe Biden a Barack Obama",
         "slova": [], "subjekty": [
             # Obama: tvář u levého okraje, odhad postavy oříznutý → x 162
             {"x": 162.5, "b": [0.0, 0.17, 0.144, 0.28], "hlavni": True, "osoba": "barack obama", "tvar": True, "typ": "tvar", "zdroj": "tvář", "problem": ""},
             # Biden: menší tvář hned vpravo → x 161 (střed postavy vlevo od Obamovy)
             {"x": 161.0, "b": [0.1456, 0.25, 0.0667, 0.13], "hlavni": True, "osoba": None, "navrh": "joe biden", "tvar": False,
              "typ": "", "zdroj": "", "problem": "nejistá shoda"}]}
    N.zapis_atomicky(K._zaznam_cesta(zid), json.dumps(z))
    from popisky.metadata import ExifTool
    et = ExifTool()
    et.zapis(f, popisek=z["popisek"])
    et.zavri()
    K.uloz(zid, [{"i": 1, "co": "potvrdit"}])
    z = K.nacti(zid)
    assert z["popisek"] == "Na snímku (zleva) Barack Obama a Joe Biden.", z["popisek"]
    assert K.vysledek_ze_zaznamu(z)["jmena"] == ["Barack Obama", "Joe Biden"]


# ---------------------------------------------------------------- hromadné „Publikum“ u fotky, která zmizela
def test_publikum_chybejici_fotka_nezacykli():
    """Hromadné „Označit jako publikum“: fotka mezitím zmizela z disku (odpojený NAS, přesun) → uloz hodí
    ChybaKontroly, oznac_publikum ji spolkne, „ceka“ zůstane a vlákno točí smyčku donekonečna (100 % CPU,
    další hromadné akce se už nikdy nespustí)."""
    zid = "b" * 20
    z = {"v": 3, "cesta": str(N.VSTUP / "neni.jpg"), "soubor": "neni.jpg", "akce": "X", "subjekty": [
        {"x": 10, "b": [0.1, 0.1, 0.1, 0.1], "hlavni": True, "osoba": None, "tvar": True, "problem": "neznámá osoba"}],
         "ceka": "publikum", "publikum": True}
    N.zapis_atomicky(K._zaznam_cesta(zid), json.dumps(z))
    t = threading.Thread(target=K.zpracuj_cekajici, daemon=True)
    t.start()
    t.join(10)
    zasekl = t.is_alive()
    if zasekl:                       # uvolnit smyčku, ať nebrzdí další testy
        K._zaznam_cesta(zid).unlink(missing_ok=True)
        t.join(10)
    assert not zasekl, "zpracuj_cekajici se zacyklil na fotce, která není na disku"


# ---------------------------------------------------------------- kopie s vlastním popiskem
def test_kopie_s_upravenym_popiskem_nedostane_text_originalu():
    """Fotka a její kopie (jiná složka). V kopii fotograf v PM upravil popisek. Oprava v Kontrole zapisovala
    do kopie popisek originálu – text z PM v kopii zmizel. Kopie má dostat jen vyměněná jména."""
    from popisky.metadata import ExifTool
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    d2 = N.VSTUP / "kopie"
    d2.mkdir()
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    shutil.copy(DATA / "obama2.jpg", d2 / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v1 = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
        v2 = p.zpracuj(d2 / "o.jpg", znovu=True)
    finally:
        p.zavri()
    assert v1["id"] == v2["id"] and v1["popisek"] == "Na snímku Barack Obama."
    et = ExifTool()
    try:
        # originál = poslední popsaný (d2/o.jpg), kopie = N.VSTUP/o.jpg – upravit popisek v kopii
        z = K.nacti(v1["id"])
        kopie = Path(z["kopie"][0])
        et.zapis(kopie, popisek="Prezident Barack Obama zdraví fotografy v Senátu.")
        osoba("Joe Biden", "Politici", DATA / "biden.jpg")
        i = next(i for i, s in enumerate(z["subjekty"]) if s.get("osoba") == "barack obama")
        K.uloz(v1["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
        assert K.pockej_na_zapis(60)
        assert et.precti(Path(z["cesta"]))["popisek"] == "Na snímku Joe Biden."
        assert et.precti(kopie)["popisek"] == "Prezident Joe Biden zdraví fotografy v Senátu.", et.precti(kopie)["popisek"]
    finally:
        et.zavri()


# ---------------------------------------------------------------- Učení nesmí obejít „Jen zapsat jméno“
def test_uceni_respektuje_jen_zapsat_jmeno():
    """V Kontrole fotograf zvolil „Jen zapsat jméno“ (neučit – helma z boku, cizí tvář). Potom v PM do popisku
    připsal dalšího člověka → Učení fotku prošlo znovu a tvář se naučila jako „takhle vypadá X“."""
    from popisky.metadata import ExifTool
    from popisky.zpracovani import naucit
    from popisky.databaze import vyrezy_osoby
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
    finally:
        p.zavri()
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("osoba") == "barack obama")
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama", "jen_jmeno": True}])
    assert K.pockej_na_zapis(60)
    assert K.nacti(v["id"])["subjekty"][i].get("neuceno") == "rucne"
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    et = ExifTool()
    try:
        et.zapis(N.VSTUP / "o.jpg", popisek="Na snímku Barack Obama a Joe Biden.")
    finally:
        et.zavri()
    naucit(hlaseni=lambda *_: None)
    assert not vyrezy_osoby("barack obama", "plus"), "Učení se naučilo tvář, u které fotograf řekl „Jen zapsat jméno“"


# ---------------------------------------------------------------- výřez tváře v Kontrole = ta tvář, na kterou fotograf klikl
def test_kontrola_bere_kliknutou_tvar_ne_nejvetsi_v_okoli(monkeypatch):
    """„Není to X“ / „Kdo je to?“ hledá tvář znovu ve výřezu okolo rámečku a brala se NEJVĚTŠÍ tvář výřezu.
    Větší soused vedle (hokejová lavička, tlačenice) pak skončil jako „tohle není X“ / fotka tváře
    u jiného člověka. Má se vzít tvář, která sedí na rámeček."""
    from popisky.tvare import TvarovyModel
    from popisky.databaze import nacti_naucene
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
        eb = _otisk(p.model, DATA / "biden.jpg")
    finally:
        p.zavri()
    z = K.nacti(v["id"])
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("tvar"))
    z["subjekty"][i].update(navrh="joe biden", osoba=None, problem="nejistá shoda: možná Joe Biden")
    K._uloz(z)
    puvodni = TvarovyModel.najdi

    def najdi(self, img, *a, **kw):
        out = puvodni(self, img, *a, **kw)
        if kw.get("s_vyrezem") and out:
            # větší soused v rohu výřezu (Biden) – skutečná tvář je ta z rámečku
            H, W = img.shape[:2]
            out.append({"box": (0.0, 0.0, W * 0.6, H * 0.6), "emb": eb.copy(), "vyrez": np.full((112, 112, 3), 50, np.uint8),
                        "skore": 0.99, "overeno": True})
        return out
    monkeypatch.setattr(TvarovyModel, "najdi", najdi)
    K.uloz(v["id"], [{"i": i, "co": "odebrat"}])
    minus = (nacti_naucene().get("joe biden") or {}).get("minus") or []
    assert minus, "„Není to Biden“ se nezapamatovalo"
    assert float(np.asarray(minus[-1]) @ eb) < 0.9, "jako „tohle není Biden“ se uložila Bidenova vlastní tvář (soused ve výřezu)"


# ---------------------------------------------------------------- přepočet × souběžné ruční určení
def test_prepocet_neprepise_soubezne_urceni(monkeypatch):
    """Po „Kdo je to?“ běží přepočet akce na pozadí. Fotograf mezitím (Enter → další fotka) určí člověka
    na fotce, kterou přepočet právě rozpoznává. Přepočet kontroloval ruční zásah jen PŘED rozpoznáním –
    po dokončení přepsal záznam i fotku a fotografovo určení zmizelo."""
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
    finally:
        p.zavri()
    assert v["kontrola"]
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    zacal, uzivatel = threading.Event(), threading.Event()
    puvodni = Popisovac.analyzuj

    def analyzuj(self, img):
        zacal.set()
        uzivatel.wait(20)                  # rozpoznávání trvá – mezitím fotograf fotku vyřeší
        return puvodni(self, img)
    monkeypatch.setattr(Popisovac, "analyzuj", analyzuj)
    t = threading.Thread(target=K.prepocitej_akci, args=("Senát",), daemon=True)
    t.start()
    assert zacal.wait(20)
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("tvar"))
    K.uloz(v["id"], [{"i": i, "co": "ignorovat"}])
    uzivatel.set()
    t.join(60)
    s = K.nacti(v["id"])["subjekty"][i]
    assert s.get("rucne") and s.get("ignorovat"), "přepočet přepsal fotografovo rozhodnutí: %r" % s


# ---------------------------------------------------------------- zápis na pozadí přežije zavření programu
def test_nedopsany_zapis_se_po_startu_dopise(monkeypatch):
    """Kontrola zapisuje do fotek na pozadí. Program se zavřel / spadl dřív, než se zápis dopsal (fronta je jen
    v paměti): záznam tvrdil „vyřešeno“, ve fotce zůstal starý popisek i štítek KONTROLA – a nic to už neopravilo."""
    from popisky.metadata import ExifTool
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
    finally:
        p.zavri()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("tvar"))
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    puvodni = K._zapis_do_fotky

    monkeypatch.setattr(K, "_zapis_do_fotky", lambda u: (_ for _ in ()).throw(RuntimeError("zavřeno")))
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    assert K.pockej_na_zapis(30)
    et = ExifTool()
    try:
        assert et.precti(N.VSTUP / "o.jpg")["popisek"] != "Na snímku Barack Obama."
        # další start programu
        monkeypatch.setattr(K, "_zapis_do_fotky", puvodni)
        K.obnov_zapisy()
        assert K.pockej_na_zapis(60)
        m = et.precti(N.VSTUP / "o.jpg")
        assert m["popisek"] == "Na snímku Barack Obama.", m["popisek"]
        assert N.nacti_nastaveni()["KLICOVE_SLOVO_KONTROLA"] not in m["klicova_slova"]
        assert "zapis_ceka" not in K.nacti(v["id"])
    finally:
        et.zavri()


def test_uceni_neceka_na_zapis_a_nauci_omyl(monkeypatch):
    """Fotograf v Kontrole opravil A → B, zápis do fotky ještě běží na pozadí (NAS). Učení mezitím četlo
    starý popisek (A) a B uložilo jako „tohle není B“ – vlastní tvář B blokovala jeho rozpoznávání."""
    from popisky.zpracovani import naucit
    from popisky.databaze import vyrezy_osoby
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
    finally:
        p.zavri()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("tvar"))
    monkeypatch.setitem(K.ZAPIS, "na_pozadi", True)
    puvodni, pust = K._zapis_do_fotky, threading.Event()

    def pomaly(u):
        pust.wait(30)
        return puvodni(u)
    monkeypatch.setattr(K, "_zapis_do_fotky", pomaly)
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])
    try:
        naucit(hlaseni=lambda *_: None)
    finally:
        pust.set()
        assert K.pockej_na_zapis(60)
    assert not vyrezy_osoby("barack obama", "minus"), "Učení z nedopsané fotky uložilo „tohle není Obama“ s jeho vlastní tváří"


def test_fotka_v_poradku_nenauci_obe_tvare_dvakrat_tehoz():
    """„X je na fotce dvakrát – zkontroluj“ (tvář + číslo dresu jiného hráče). Fotograf klikne „Fotka je v pořádku“
    – obě tváře se potvrdily jako X a k X se uložila i cizí tvář (magnet)."""
    from popisky.databaze import Databaze
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "two_people.jpg", N.VSTUP / "t.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "t.jpg", znovu=True)
    finally:
        p.zavri()
    z = K.nacti(v["id"])
    tv = [s for s in z["subjekty"] if s.get("tvar")]
    assert len(tv) == 2
    for s, typ in zip(tv, ("tvar", "cislo")):
        s.update(osoba="barack obama", hlavni=True, typ=typ, navrh=None, rucne=False,
                 problem="Barack Obama je na fotce dvakrát – zkontroluj")
    K._uloz(z)
    r = K.hotovo_zbytek_ignorovat(v["id"])          # dřív: ChybaKontroly „Není co potvrdit.“
    assert not r["kontrola"] and r["osoby"] == ["Barack Obama"], r
    ref = [f.name for f in Databaze().osoba("Barack Obama").reference if f.name.startswith("kontrola-")]
    assert not ref, "„Fotka je v pořádku“ uložila k Obamovi tváře obou lidí: %r" % ref


def test_prehodnot_neporovnava_otisky_jineho_modelu():
    """Otevření fotky v Kontrole porovná neurčené tváře s galerií. Záznam z jiného modelu tváří (SFace × EdgeFace)
    má otisky v jiném prostoru – porovnání dává náhodná jména (nebo spadne na rozměru)."""
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    import shutil
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "o.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "o.jpg", znovu=True)
    finally:
        p.zavri()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    z = K.nacti(v["id"])
    z["m"] = "jiny-model-512"
    K._uloz(z)
    assert K.prehodnot(v["id"]) is False
    assert not any(s.get("osoba") for s in K.nacti(v["id"])["subjekty"])
