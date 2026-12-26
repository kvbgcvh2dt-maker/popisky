"""Audit 12 (2.9.1): méně zbytečné Kontroly – rozmazaní lidé v pozadí, rozpor tváře a čísla dresu, samoučení
z velmi jistých shod, série snímků, řazení Kontroly podle přínosu, přehled záměn, příprava před zápasem."""
import json
import shutil
import time

import cv2
import numpy as np
import pytest
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import dresy, kontrola as K, priprava, samouceni, serie, server, zameny
from popisky.databaze import vyrezy_osoby
from popisky.zpracovani import Popisovac, emb_kod, naucit

D = 128


def smer(i):
    v = np.zeros(D, np.float32)
    v[i] = 1
    return v


def podobny(i, sim, j=100):
    """Vektor s podobností sim ke směru i (zbytek jde do vlastního směru j)."""
    return (sim * smer(i) + np.sqrt(1 - sim * sim) * smer(j)).astype(np.float32)


def tvar(x, emb, ostrost=0.3, w=80, skore=0.95):
    return {"box": (float(x), 200.0, float(w), float(w)), "emb": emb, "skore": skore, "overeno": True,
            "ostrost": ostrost, "_e_hotovo": True, "pohled": (0.05, 0.4)}


@pytest.fixture
def zapas(monkeypatch):
    """Popisovac zápasu: hráči 0–3 (č. 10–13) mají tvář ve směru i, hráč Bez Fotky (č. 20) žádnou."""
    (N.SOUPISKY / "FC Domaci Klub.csv").write_text(
        "10;Hrac Nula\n11;Hrac Jedna\n12;Hrac Dva\n13;Hrac Tri\n20;Bez Fotky\n", encoding="utf-8")
    a = akce("Zápas", tymy=[("FC Domaci Klub", "")], popisek="Zápas. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    p.galerie = {k: np.stack([smer(i)]) for i, k in enumerate(("hrac nula", "hrac jedna", "hrac dva", "hrac tri"))}
    p.galerie["cizi clovek"] = np.stack([smer(9)])
    cisla = {}
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    monkeypatch.setattr(dresy, "najdi_postavy", lambda img: [])
    monkeypatch.setattr(p, "rozpoznej_dres", lambda img, box, **kw: cisla.get(round(box[0]), (None, None, "", "", [])))
    p.cisla = cisla
    yield p
    p.zavri()


def analyzuj(p, *tvare):
    return p.analyzuj(np.zeros((1000, 1500, 3), np.uint8), [dict(t) for t in tvare])


def podle(subj, x):
    return next(s for s in subj if s["tvar"]["box"][0] == x)


def cislo(p, x, w, klic, c):
    p.cisla[round(max(0.0, x - w * 1.5))] = (klic, c, "", "", [])


# ---------------------------------------------------------------- rozmazané pozadí
def test_rozmazany_divak_za_hracem_nejde_do_kontroly(zapas):
    s = analyzuj(zapas, tvar(100, podobny(0, .9), .30), tvar(600, smer(50), .08))
    assert podle(s, 100)["osoba"] == "hrac nula"
    d = podle(s, 600)
    assert not d["hlavni"] and not d["problem"]


def test_ostry_nebo_tuseny_neznamy_se_hlasi_dal(zapas):
    s = analyzuj(zapas, tvar(100, podobny(0, .9), .30), tvar(400, smer(50), .20),          # ostrý neznámý
                 tvar(700, podobny(1, .42), .08), tvar(1000, smer(51), .08, w=20))          # „možná“, příliš malá na měření
    assert podle(s, 400)["problem"] and podle(s, 400)["hlavni"]
    assert podle(s, 700)["navrh"] == "hrac jedna" and podle(s, 700)["hlavni"]


def test_rozmazane_vsechno_nebo_nikdo_poznany(zapas):
    s = analyzuj(zapas, tvar(100, smer(40), .30), tvar(600, smer(50), .08))                # nikdo poznaný – není s čím srovnat
    assert all(x["hlavni"] and x["problem"] for x in s)
    s = analyzuj(zapas, tvar(100, podobny(0, .9), .10), tvar(600, smer(50), .08))          # celá fotka měkká
    assert podle(s, 600)["hlavni"] and podle(s, 600)["problem"]


def test_divadlo_rozmazany_herec_vzadu_zustava(zapas):
    """Mimo sport se nic nemění: neostrý člověk vzadu na jevišti může být důležitý."""
    zapas.tymy = []
    s = analyzuj(zapas, tvar(100, podobny(0, .9), .30), tvar(600, smer(50), .05))
    assert podle(s, 600)["hlavni"] and podle(s, 600)["problem"]


# ---------------------------------------------------------------- tvář × číslo
def test_rozpor_tvare_a_cisla_jde_do_kontroly_a_cislo_plati(zapas):
    cislo(zapas, 600, 80, "hrac dva", "12")
    s = podle(analyzuj(zapas, tvar(600, podobny(1, .45))), 600)
    assert s["osoba"] == "hrac dva" and s["typ"] == "cislo"
    assert "Hrac Jedna" in s["problem"] and "12" in s["problem"] and s["_zamena"] == "hrac jedna"


def test_shoda_tvare_a_cisla_neni_rozpor_a_je_velmi_jista(zapas):
    cislo(zapas, 600, 80, "hrac dva", "12")
    s = podle(analyzuj(zapas, tvar(600, podobny(2, .42))), 600)
    assert s["osoba"] == "hrac dva" and not s["problem"] and s["_vj"]


def test_hrac_bez_fotek_kvuli_nahodne_podobe_do_kontroly_nejde(zapas):
    cislo(zapas, 600, 80, "bez fotky", "20")
    s = podle(analyzuj(zapas, tvar(600, podobny(9, .46))), 600)           # podobá se někomu mimo akci
    assert s["osoba"] == "bez fotky" and not s["problem"]
    s = podle(analyzuj(zapas, tvar(600, podobny(1, .46))), 600)           # podobá se spoluhráči ze zápasu
    assert s["osoba"] == "bez fotky" and s["problem"]


def test_velmi_jista_jen_s_rezervou(zapas):
    s = analyzuj(zapas, tvar(100, podobny(0, .55)), tvar(600, podobny(1, .75)),
                 tvar(1000, (.72 * smer(2) + .66 * smer(3) + .2 * smer(90)).astype(np.float32)))
    assert podle(s, 100)["osoba"] and not podle(s, 100)["_vj"]            # jistá, ne velmi
    assert podle(s, 600)["_vj"]
    assert not podle(s, 1000)["_vj"]                                      # dva podobní lidé


# ---------------------------------------------------------------- samoučení
def _obama(tmp, jm="a.jpg", **kw):
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="Senát. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], **kw)
    f, = do_vstupu(DATA / "obama2.jpg", jmena=[jm])
    return a, f


def _popis(a, f, nanecisto=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(f, znovu=True, nanecisto=nanecisto)
        n = samouceni.nauc(p, [v["id"]])
    finally:
        p.zavri()
    return v, n


@pytest.fixture
def snadno(monkeypatch):
    """Dvě fotky téhož člověka mají u SFace podobnost ~0,5–0,8 – práh „velmi jistá“ pro test snížit."""
    monkeypatch.setattr(Popisovac, "VELMI_JISTA_NAVIC", -0.05)
    monkeypatch.setattr(samouceni, "STEJNA", 0.97)
    monkeypatch.setattr(samouceni, "MIN_OSTROST", 0.0)


def test_samouceni_nauci_pouzije_a_nesdili(tmp_path, snadno):
    from popisky import synchronizace as S
    a, f = _obama(tmp_path)
    v, (n, jm) = _popis(a, f)
    assert v["jmena"] == ["Barack Obama"] and n == 1 and jm == ["Barack Obama"]
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        assert len(p.galerie["barack obama"]) == 2                        # fotka z databáze + samonaučená
        assert samouceni.nauc(p, [v["id"]])[0] == 0                       # podruhé nic nového
    finally:
        p.zavri()
    assert not vyrezy_osoby("barack obama", "plus")
    assert not any("samo" in x for x in S._soubory_db())
    from popisky.sdileni import export_databaze
    import zipfile
    with zipfile.ZipFile(export_databaze(cil_slozka=tmp_path)[0]) as z:
        assert any("obama" in x.lower() for x in z.namelist())
        assert not any("samo" in x for x in z.namelist())


def test_samouceni_jen_z_popsanych_a_jde_vypnout(tmp_path, snadno):
    a, f = _obama(tmp_path)
    assert _popis(a, f, nanecisto=True)[1][0] == 0
    N.nastav_hodnotu("UCIT_SE_SAMO", "ne")
    assert _popis(a, f)[1][0] == 0


def test_oprava_v_kontrole_samonaucenou_tvar_zrusi(tmp_path, snadno):
    a, f = _obama(tmp_path)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    v, (n, _j) = _popis(a, f)
    assert n == 1
    vid = samouceni.nacti()[0]["vid"]
    z = K.nacti(v["id"])
    i = next(i for i, s in enumerate(z["subjekty"]) if s.get("osoba"))
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert samouceni.nacti() == [] and not samouceni.cesta(vid).exists()
    p = zameny.prehled()
    assert [(x["spatne"], x["spravne"], x["pocet"]) for x in p] == [("Barack Obama", "Joe Biden", 1)]
    assert p[0]["pricina"]["typ"] == "foto" and p[0]["pricina"]["soubor"] == "0.jpg"
    assert meta(f)["osoby"] == ["Joe Biden"]


def test_uceni_nahradi_samonaucenou_potvrzenou(tmp_path, snadno):
    a, f = _obama(tmp_path)
    assert _popis(a, f)[1][0] == 1
    naucit(lambda *_: None)
    assert samouceni.nacti() == [] and len(vyrezy_osoby("barack obama", "plus")) == 1


def test_samonaucene_pri_prejmenovani_a_smazani(tmp_path, snadno):
    from popisky import sprava
    a, f = _obama(tmp_path)
    _popis(a, f)
    sprava.uloz_osobu("Barack Obama", {"jmeno": "Barack Obama Ml", "skupina": "Politici"})
    assert [x["k"] for x in samouceni.nacti()] == ["barack obama ml"]
    sprava.smaz_osoby(["Barack Obama Ml"])
    assert samouceni.nacti() == []


def test_vychozi_prah_velmi_jista_je_prisny(tmp_path):
    """Bez úprav prahů se obyčejná jistá shoda sama neučí."""
    a, f = _obama(tmp_path)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    p.zavri()
    p.v_akci = {"x"}
    p.posledni_odstup = .5
    assert not p.velmi_jista("x", p.n["JISTA_SHODA"] + .05) and p.velmi_jista("x", p.n["JISTA_SHODA"] + .11)
    p.posledni_odstup = .10
    assert not p.velmi_jista("x", .9)


# ---------------------------------------------------------------- série snímků
def zaznam(zid, datum, subj, akce_nazev="Zápas", **kw):
    f = N.VSTUP / f"{zid}.jpg"
    if not f.exists():
        cv2.imwrite(str(f), np.full((200, 300, 3), 90, np.uint8))
    z = {"v": 3, "m": "sface-2021dec", "z": 1, "datum": datum, "cesta": str(f), "soubor": f.name, "akce": akce_nazev,
         "cas": time.time(), "sablona": "Zápas. [[Na snímku %JMENA%.]]", "nahrady": {}, "popisek": "Zápas.", "jmena_text": "",
         "slova": [], "nauceno": None, "nanecisto": True, "subjekty": subj, **kw}
    N.zapis_atomicky(K._zaznam_cesta(zid), json.dumps(z))
    return zid


def su(emb, osoba=None, x=.2, **kw):
    return {"x": x * 300, "b": [x, .2, .1, .15], "hlavni": True, "osoba": osoba, "navrh": None, "tvar": True, "e": emb_kod(emb),
            "typ": "tvar" if osoba else "", "zdroj": "tvář" if osoba else "", "problem": "" if osoba else "neznámá osoba", **kw}


@pytest.fixture
def sface(zapas):
    if zapas.model.id != "sface-2021dec":
        pytest.skip("test počítá s prahy SFace")
    return zapas


def test_serie_doplni_jmeno_ze_sousedniho_snimku(sface):
    zaznam("a1", "2026:12:20 18:00:01", [su(smer(5), "hrac jedna")])
    zaznam("a2", "2026:12:20 18:00:02", [su(podobny(5, .8))])
    zaznam("a3", "2026:12:20 18:00:09", [su(podobny(5, .8))])             # mimo okno 2 s
    assert serie.dopln(sface, "Zápas") == ["a2"]
    s = K.nacti("a2")["subjekty"][0]
    assert s["osoba"] == "hrac jedna" and s["typ"] == "serie" and not s["problem"]
    assert "Hrac Jedna" in K.nacti("a2")["popisek"] and not K.ke_kontrole(K.nacti("a2"))
    assert K.nacti("a3")["subjekty"][0]["osoba"] is None


def test_serie_neretezi_a_mensi_podobnost_jen_navrhne(sface):
    zaznam("b1", "2026:12:20 18:00:01", [su(smer(5), "hrac jedna")])
    zaznam("b2", "2026:12:20 18:00:03", [su(podobny(5, .55))])
    zaznam("b3", "2026:12:20 18:00:05", [su(podobny(5, .55))])            # soused b2 (odhad) nesmí být vzorem
    serie.dopln(sface, "Zápas")
    s = K.nacti("b2")["subjekty"][0]
    assert s["osoba"] is None and s["navrh"] == "hrac jedna" and "možná" in s["problem"]
    assert K.nacti("b3")["subjekty"][0]["navrh"] is None


def test_serie_respektuje_cislo_navrh_a_neni_to_on(sface):
    v = podobny(5, .85)
    zaznam("c1", "2026:12:20 18:00:01", [su(smer(5), "hrac jedna")])
    zaznam("c2", "2026:12:20 18:00:02", [su(v, c="12")])                  # na dresu přečtené jiné číslo
    zaznam("c3", "2026:12:20 18:00:02", [su(v, navrh="hrac dva")])
    zaznam("c5", "2026:12:20 18:00:02", [su(v, x=.2), su(smer(60), "hrac jedna", x=.6)])  # už na fotce je
    serie.dopln(sface, "Zápas")
    assert [K.nacti(i)["subjekty"][0]["osoba"] for i in ("c2", "c3", "c5")] == [None] * 3
    sface.minus = {"hrac jedna": np.stack([v])}
    zaznam("c4", "2026:12:20 18:00:02", [su(v)])
    serie.dopln(sface, "Zápas", jen={"c4"})
    assert K.nacti("c4")["subjekty"][0]["osoba"] is None


def test_serie_po_oprave_vzoru_odvozene_jmeno_zmizi(sface):
    zaznam("d1", "2026:12:20 18:00:01", [su(smer(5), "hrac jedna")])
    zaznam("d2", "2026:12:20 18:00:02", [su(podobny(5, .9))])
    serie.dopln(sface, "Zápas")
    z = json.loads(K._zaznam_cesta("d1").read_text())
    z["subjekty"][0].update(osoba="hrac dva", rucne=True)
    N.zapis_atomicky(K._zaznam_cesta("d1"), json.dumps(z))
    assert serie.odvozene_od("d1") == {"d2"}
    serie.dopln(sface, "Zápas")
    assert K.nacti("d2")["subjekty"][0]["osoba"] == "hrac dva"


def test_ze_serie_se_program_neuci(tmp_path):
    a, f = _obama(tmp_path)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    v = p.zpracuj(f, znovu=True)
    p.zavri()
    z = json.loads(K._zaznam_cesta(v["id"]).read_text())
    for s in z["subjekty"]:
        if s.get("osoba"):
            s["typ"] = "serie"
    N.zapis_atomicky(K._zaznam_cesta(v["id"]), json.dumps(z))
    naucit(lambda *_: None)
    assert not vyrezy_osoby("barack obama", "plus")


# ---------------------------------------------------------------- pořadí Kontroly
def test_kontrola_nejdriv_fotka_ktera_vyresi_nejvic(sface):
    zaznam("e1", "", [su(smer(20))])                                       # nikde jinde není
    for i in range(3):
        zaznam(f"f{i}", "", [su(podobny(30, .95, 101 + i))])               # tentýž neznámý 3×
    zaznam("g1", "", [su(smer(30)), su(smer(40), x=.5)])                   # ten neznámý + druhý opakovaný
    zaznam("g2", "", [su(podobny(40, .95, 110))])
    zaznam("h1", "", [su(smer(30))], "Jiná")                               # jiná akce se nepočítá
    zaznam("ok", "", [su(smer(30), "hrac jedna")])
    s = K.serad_podle_prinosu(K.seznam())
    assert s[0]["id"] == "g1" and s[0]["resi"] == 4
    assert [x["id"] for x in s if x.get("resi")] == ["g1"]                 # zbytek už g1 pokryla
    assert s[-1]["id"] == "ok" and len(s) == 8 and len({x["id"] for x in s}) == 8


def test_kontrola_bez_opakovani_zustava_poradi(sface):
    for i in range(4):
        zaznam(f"i{i}", "", [su(smer(20 + i))])
    puv = [x["id"] for x in K.seznam()]
    assert [x["id"] for x in K.serad_podle_prinosu(K.seznam())] == puv


# ---------------------------------------------------------------- záměny, příprava
def test_zamena_i_po_neni_to_on(tmp_path):
    a, f = _obama(tmp_path)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    v = p.zpracuj(f, znovu=True)
    p.zavri()
    i = next(i for i, s in enumerate(K.nacti(v["id"])["subjekty"]) if s.get("osoba"))
    K.uloz(v["id"], [{"i": i, "co": "odebrat"}])
    assert zameny.nacti() == []
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Joe Biden"}])
    assert [(x["spatne"], x["spravne"]) for x in zameny.nacti()] == [("barack obama", "joe biden")]
    K.uloz(v["id"], [{"i": i, "co": "osoba", "jmeno": "Barack Obama"}])    # oprava vlastního překliku není záměna programu
    assert len(zameny.nacti()) == 1
    zameny.skryj("Barack Obama", "Joe Biden")
    assert zameny.prehled() == []


def test_priprava_pred_zapasem(zapas):
    osoba("Hrac Nula", "Fotbal", *[DATA / "obama.jpg"] * 4)
    osoba("Hrac Jedna", "Fotbal", DATA / "biden.jpg")
    r = priprava.prehled("Zápas")
    t, = r["tymy"]
    assert t["klub"] == "FC Domaci Klub" and t["celkem"] == 5
    assert "Hrac Nula" not in [h["jmeno"] for h in t["malo"]]
    assert t["malo"][-1]["jmeno"] == "Hrac Jedna" and t["malo"][-1]["fotek"] == 1
    assert priprava.prehled("../x") == {"tymy": [], "chybi_soupiska": []}


# ---------------------------------------------------------------- celý průchod serverem
def test_popsani_serveru_se_samo_nauci(tmp_path, snadno):
    a, f = _obama(tmp_path)
    server.ULOHA.reset()
    server.ULOHA.bezi = True
    server._popis_bez("Senát", N.VSTUP, True, False, na_miste=True)
    assert any("sám naučil" in str(x) for x in server.ULOHA.log), server.ULOHA.log
    assert len(samouceni.nacti()) == 1 and meta(f)["osoby"] == ["Barack Obama"]


def test_helma_z_profilu_serii_ani_rozpor_nespusti(sface):
    profil = {"po": [0.8, 0.15]}
    zaznam("j1", "2026:12:20 18:00:01", [su(smer(5), "hrac jedna")])
    zaznam("j2", "2026:12:20 18:00:02", [su(podobny(5, .9), **profil)])
    zaznam("j3", "2026:12:20 18:00:21", [su(smer(5), "hrac jedna", **profil)])
    zaznam("j4", "2026:12:20 18:00:22", [su(podobny(5, .9))])
    assert serie.dopln(sface, "Zápas") == []
    cislo(sface, 600, 80, "hrac dva", "12")
    s = podle(analyzuj(sface, dict(tvar(600, podobny(1, .45)), pohled=(0.8, 0.15))), 600)
    assert s["osoba"] == "hrac dva" and not s["problem"]


def test_jmeno_ze_serie_se_zapise_do_fotky(tmp_path):
    """Načíst → série doplní jméno → Popsat ho zapíše do popisku, Person Shown i klíčových slov, KONTROLA zmizí."""
    import subprocess
    a, f = _obama(tmp_path)
    g = N.VSTUP / "b.jpg"
    im = cv2.imread(str(f))
    cv2.imwrite(str(g), cv2.convertScaleAbs(im, alpha=0.9))
    for x, t in ((f, "2026:12:20 18:00:01"), (g, "2026:12:20 18:00:02")):
        subprocess.run(["exiftool", "-q", "-overwrite_original", f"-DateTimeOriginal={t}", str(x)], check=True)
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        ids = [p.zpracuj(x, nanecisto=True)["id"] for x in (f, g)]
        z = json.loads(K._zaznam_cesta(ids[1]).read_text())
        s = next(s for s in z["subjekty"] if s.get("osoba"))
        s.update(osoba=None, zdroj="", typ="", problem="neznámá osoba")          # jako by ho na druhé program nepoznal
        z["kontrola"] = ["neznámá osoba"]
        N.zapis_atomicky(K._zaznam_cesta(ids[1]), json.dumps(z))
        assert serie.dopln(p, "Senát", jen=set(ids)) == [ids[1]]
        v = p.zpracuj(g)
    finally:
        p.zavri()
    assert v["jmena"] == ["Barack Obama"] and v["zdroje"] == ["série snímků"] and not v["kontrola"]
    m = meta(g)
    assert m["osoby"] == ["Barack Obama"] and "Barack Obama" in m["popisek"]
    assert "Barack Obama" in m["klicova_slova"] and "KONTROLA" not in m["klicova_slova"]
