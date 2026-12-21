"""Audit A1: rozpoznání -> rozhodnutí -> zápis (reprodukční testy; ty, které selhávají, ukazují chybu)."""
import cv2
import numpy as np
from conftest import N, DATA, osoba, akce, meta
from popisky import kontrola as K
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene, zapis_info
from popisky.metadata import ExifTool


def _kop(src, jm, jas):
    img = cv2.imread(str(src)); cv2.imwrite(str(N.VSTUP / jm), cv2.convertScaleAbs(img, alpha=1, beta=jas)); return N.VSTUP / jm


def _pop(a, *f, nanecisto=False):
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        return [p.zpracuj(x, znovu=True, nanecisto=nanecisto) for x in f]
    finally:
        p.zavri()


def _zapis(f, **kw):
    et = ExifTool()
    try:
        et.zapis(f, **kw)
    finally:
        et.zavri()


def _subj(p, emb, tx, tw, W=2000, H=1200):
    """Samostatná tvář tak, jak ji vytvoří analyzuj() (odhad postavy pod tváří)."""
    ty, th = 100, tw * 1.3
    bx0, by0 = max(0.0, tx - tw * 1.5), max(0.0, ty)
    return {"box": (bx0, by0, min(W, tx + tw * 2.5) - bx0, min(H, ty + th * 6) - by0), "postava": False,
            "tvar": {"emb": emb, "box": (tx, ty, tw, th)}, "hlavni": True, "osoba": None, "navrh": None,
            "problem": "neznámá osoba", "zdroj": "", "typ": ""}


# ---------------------------------------------------------------- 1) z_popisku: pořadí podle levého okraje odhadu postavy
def test_z_popisku_poradi_zleva_podle_tvare():
    """Fotograf napsal „Jan Novák a Petr Svoboda“ (zleva). Vlevo menší tvář, vpravo větší.
    Levý okraj odhadnuté postavy (tx − 1,5·tw) velké tváře vpravo leží víc vlevo než u malé tváře vlevo."""
    osoba("Jan Novák", "Politici", popis="poslanec"); osoba("Petr Svoboda", "Politici", popis="senátor")
    a = akce("A", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["Politici"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        rng = np.random.default_rng(1)
        e1, e2 = (v / np.linalg.norm(v) for v in rng.normal(size=(2, 128)).astype(np.float32))
        vlevo, vpravo = _subj(p, e1, tx=400, tw=80), _subj(p, e2, tx=600, tw=300)
        navic = p.z_popisku([vpravo, vlevo], "Jan Novák a Petr Svoboda")
        assert navic == []
        assert vlevo["osoba"] == N.normalizuj("Jan Novák") and vpravo["osoba"] == N.normalizuj("Petr Svoboda"), (vlevo["osoba"], vpravo["osoba"])
    finally:
        p.zavri()


# ---------------------------------------------------------------- 2) z_popisku: „možná X“ + X v popisku (víc jmen než tváří)
def test_z_popisku_navrh_potvrzeny_popiskem():
    """Popisek zmiňuje Obamu (má fotky) a trenéra bez fotek. Na fotce jediná neznámá tvář s návrhem „možná Obama“.
    Větev „nav“ v z_popisku má tvář přiřadit Obamovi – jenže Obama byl ze „zbyle“ vyřazen o řádek dřív (je v galerii)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Jan Trenér", "Politici", popis="trenér")
    a = akce("B", popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["Politici"])
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        e = p.galerie["barack obama"][0]
        s = _subj(p, e, tx=400, tw=200)
        s["navrh"] = "barack obama"
        navic = p.z_popisku([s], "Barack Obama a Jan Trenér")
        assert s["osoba"] == "barack obama", (s["osoba"], navic)
    finally:
        p.zavri()


# ---------------------------------------------------------------- 3) „To není X“ obejité přes vlastní popisek programu
def test_znovu_nevrati_jmeno_po_to_neni_on():
    """Obama má omylem Bidenovu fotku -> na fotce Bidena zapíše „Barack Obama“ (jistě). Na jiné fotce série
    fotograf klikne „To není on“. „Popsat znovu“ (na místě) první fotky: rozpoznání Obamu vyřadí (minus),
    ale z_popisku najde „Barack Obama“ v popisku, který tam zapsal sám program, a přiřadí ho zpět bez KONTROLY."""
    osoba("Barack Obama", "Politici", DATA / "biden.jpg")
    a = akce("C", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    img = cv2.imread(str(DATA / "two_people.jpg")); img = img[:, img.shape[1] // 2:]       # jen Biden (vpravo)
    f1, f2 = N.VSTUP / "c1.jpg", N.VSTUP / "c2.jpg"
    cv2.imwrite(str(f1), cv2.convertScaleAbs(img, alpha=1, beta=3)); cv2.imwrite(str(f2), cv2.convertScaleAbs(img, alpha=1, beta=9))
    v1, v2 = _pop(a, f1, f2)
    assert v1["jmena"] == ["Barack Obama"] and v2["jmena"] == ["Barack Obama"]
    i = next(s["i"] for s in K.detail(v2["id"])["subjekty"] if s["osoba"] == "Barack Obama")
    K.uloz(v2["id"], [{"i": i, "co": "odebrat"}])
    # kontrola: nová fotka série už Obamu nedostane (minus funguje)
    f3 = N.VSTUP / "c3.jpg"; cv2.imwrite(str(f3), cv2.convertScaleAbs(img, alpha=1, beta=6))
    v3, = _pop(a, f3)
    assert v3["jmena"] == [], v3["jmena"]
    v1b, = _pop(a, f1)                                      # Popsat znovu první fotky
    assert v1b["jmena"] != ["Barack Obama"] or v1b["kontrola"], (v1b["zdroje"], v1b["kontrola"])


# ---------------------------------------------------------------- 4) učení: popisek bez jmen -> správně poznaný = „omyl“
def test_uceni_popisek_bez_jmen_neni_omyl():
    """Fotka má vlastní popisek z PM bez %JMENA% a popisek akce ho nepřepisuje: jméno jde jen do Person Shown.
    naucit() hledá jména v textu popisku -> Obamu nenajde a zapamatuje si „tohle není Obama“ (minus)."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("D", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], prepsat_popisek=False)
    f = _kop(DATA / "obama.jpg", "d.jpg", 4)
    _zapis(f, popisek="Projev na summitu v Praze.")
    v, = _pop(a, f)
    assert v["jmena"] == ["Barack Obama"]
    assert meta(f)["osoby"] == ["Barack Obama"] and meta(f)["popisek"] == "Projev na summitu v Praze."
    naucit(hlaseni=lambda *_: None)
    g = nacti_naucene()
    assert not (g.get("barack obama") or {}).get("minus"), "správně poznaný Obama naučen jako omyl"


# ---------------------------------------------------------------- 5) učení: jméno v jazyce popisku -> „omyl“
def test_uceni_jmeno_v_jinem_jazyce_neni_omyl():
    """Akce v maďarštině, osoba má maďarskou podobu jména (pořadí příjmení–jméno). Do popisku jde maďarská podoba,
    naucit() hledá jen české jméno -> „omyl“."""
    d = osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    zapis_info(d, {"strana": "", "popisy": {"hu": "elnök"}, "jmena": {"hu": "Obama Barack"}})
    a = akce("E", popisek="[[Képünkön %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], jazyk="hu")
    f = _kop(DATA / "obama.jpg", "e.jpg", 6)
    v, = _pop(a, f)
    assert "Obama Barack" in meta(f)["popisek"]
    naucit(hlaseni=lambda *_: None)
    assert not (nacti_naucene().get("barack obama") or {}).get("minus"), "správně poznaný Obama naučen jako omyl"


# ---------------------------------------------------------------- 6) KONTROLA jen kvůli chybějící funkci
def test_chybi_funkce_kontrola_konzistentni():
    """Formát chce funkci, osoba ji nemá: zpracuj() dá štítek KONTROLA do fotky i do záznamu,
    ale Kontrola (ke_kontrole/seznam) fotku nevidí -> štítek nejde odstranit přes Kontrolu."""
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("F", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno} ({popis})", skupiny=["Politici"])
    f = _kop(DATA / "obama.jpg", "f.jpg", 2)
    v, = _pop(a, f)
    zapsano = "KONTROLA" in meta(f)["klicova_slova"]
    z = K.nacti(v["id"])
    v_kontrole = any(x["id"] == v["id"] for x in K.seznam(jen_kontrola=True))
    assert zapsano == v_kontrole == K.ke_kontrole(z), (zapsano, v_kontrole, K.ke_kontrole(z), z["kontrola"])


# ---------------------------------------------------------------- 7) Popsat znovu po úpravě popisku v PM
def test_znovu_po_uprave_popisku_vymeni_jmeno():
    """Fotka zapsaná se jménem X (omyl v databázi). Fotograf v PM popisek doplnil. Databáze se opraví
    a fotograf dá „Popsat znovu“ (na místě): Person Shown = Biden, ale popisek dál tvrdí Obama
    a klíčové slovo Obama zůstane."""
    d = osoba("Barack Obama", "Politici", DATA / "biden.jpg")
    a = akce("G", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"], prepsat_popisek=False)
    f = _kop(DATA / "biden.jpg", "g.jpg", 3)
    v, = _pop(a, f)
    assert meta(f)["popisek"] == "Na snímku Barack Obama."
    _zapis(f, popisek="Na snímku Barack Obama. Foto: archiv")
    import shutil
    shutil.rmtree(d)
    osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    v2, = _pop(a, f)
    m = meta(f)
    assert m["osoby"] == ["Joe Biden"]
    assert ("Barack Obama" not in m["popisek"], "Barack Obama" not in m["klicova_slova"]) == (True, True), \
        (m["popisek"], m["klicova_slova"])


# ---------------------------------------------------------------- 8) učení: jméno jako podřetězec jiného jména
def test_uceni_podretezec_jmena():
    """Program zapsal „Jan Novák“, fotograf v PM opravil na „Jan Nováková“. naucit() hledá jména jako podřetězce,
    takže „jan novák“ v „jan nováková“ najde -> chybnou tvář přidá Novákovi jako potvrzenou (plus), omyl si nezapamatuje."""
    osoba("Jan Novák", "Politici", DATA / "obama.jpg"); osoba("Jan Nováková", "Politici", popis="poslankyně")
    a = akce("P", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Politici"])
    f = _kop(DATA / "obama.jpg", "p.jpg", 5)
    v, = _pop(a, f)
    assert v["jmena"] == ["Jan Novák"]
    _zapis(f, popisek="Na snímku Jan Nováková.", osoby=["Jan Nováková"])
    naucit(hlaseni=lambda *_: None)
    g = nacti_naucene().get(N.normalizuj("Jan Novák")) or {}
    assert not g.get("plus") and g.get("minus"), ("plus", len(g.get("plus", [])), "minus", len(g.get("minus", [])))
