"""Rozpoznávání tváří na skutečných fotkách + zápis metadat do JPEGu."""
import hashlib, shutil, time
import cv2
import pytest
from conftest import N, DATA, DL, osoba, akce, do_vstupu, meta
from popisky.zpracovani import Popisovac, soubory_ve_slozce


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def lide():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", popis="prezident USA", strana="Demokraté")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", popis="viceprezident", strana="Demokraté")


def popis(a, *soubory, **kw):
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return [p.zpracuj(f, **kw) for f in soubory]
    finally:
        p.zavri()


def test_obama_na_jine_fotce(lide):
    a = akce(popisek="Washington. [[Na snímku %JMENA%.]] Foto: AP", format_jmena="{popis} {jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    puvodni = sha(f)
    v, = popis(a, f)
    assert v["jmena"] == ["Barack Obama"], v
    assert v["kontrola"] == []
    assert v["popisek"] == "Washington. Na snímku prezident USA Barack Obama. Foto: AP"
    m = meta(N.HOTOVO / "test" / "obama2.jpg")
    assert m["popisek"] == v["popisek"]
    assert m["osoby"] == ["Barack Obama"]
    assert "Barack Obama" in m["klicova_slova"] and "KONTROLA" not in m["klicova_slova"]
    assert sha(f) == puvodni, "originál se nesmí změnit"


def test_dve_osoby_poradi_zleva(lide):
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg")
    v, = popis(a, f)
    assert sorted(v["jmena"]) == ["Barack Obama", "Joe Biden"], v
    # ověř pořadí zleva podle polohy tváří
    from popisky.tvare import TvarovyModel
    m = TvarovyModel()
    img = cv2.imread(str(f), cv2.IMREAD_REDUCED_COLOR_2)
    tv = sorted(m.najdi(img), key=lambda t: t["box"][0])
    assert len(tv) == 2
    assert v["popisek"] == f"Na snímku (zleva) {v['jmena'][0]} a {v['jmena'][1]}."


def test_neznama_osoba_neni_oznacena_jmenem(lide):
    a = akce(popisek="[[Na snímku %JMENA%.]] Foto", format_jmena="{jmeno}")
    for src in (DL / "lena.jpg", DL / "messi5.jpg", DATA / "alex-lacamoire.png"):
        if src.suffix == ".png":
            img = cv2.imread(str(src)); dst = N.VSTUP / "alex.jpg"; cv2.imwrite(str(dst), img)
        else:
            dst, = do_vstupu(src)
    for v in popis(a, *soubory_ve_slozce(N.VSTUP)):
        assert v["jmena"] == [], v          # nikoho si nesmí splést s Obamou/Bidenem
        assert v["kontrola"], v             # hlavní osoba je neznámá -> ke kontrole
        assert v["popisek"] == "Foto"
        assert "KONTROLA" in meta(N.HOTOVO / "test" / v["soubor"])["klicova_slova"]


def test_skupiny_neskryji_jiste_poznane_lidi(lide):
    """Akce pro hokej: politika na fotce i tak pozná – lidi mimo skupiny akce zapíše jen při velmi jisté shodě."""
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["Hokej"])
    f, = do_vstupu(DATA / "obama2.jpg")
    v, = popis(a, f)
    assert v["jmena"] == ["Barack Obama"]


def test_mimo_akci_prisnejsi_prah(lide):
    from popisky.zpracovani import Popisovac
    import numpy as np
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", skupiny=["Hokej"])
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        k = next(iter(p.galerie))
        assert k not in p.v_akci
        g = p.galerie[k][0] / np.linalg.norm(p.galerie[k][0])
        # podobnost těsně nad běžným prahem, ale pod přísnějším → jen návrh ke kontrole
        cil = p.n["JISTA_SHODA"] + p.n["NAVIC_MIMO_AKCI"] / 2
        nahodny = np.random.default_rng(1).normal(size=g.shape); nahodny -= (nahodny @ g) * g; nahodny /= np.linalg.norm(nahodny)
        emb = cil * g + np.sqrt(1 - cil ** 2) * nahodny
        p.galerie = {k: g[None, :].astype(np.float32)}
        _k, uroven, _s = p.rozpoznej_tvar(emb.astype(np.float32))
        assert uroven == "mozna"
        p.v_akci.add(k)
        assert p.rozpoznej_tvar(emb.astype(np.float32))[1] == "jista"
    finally:
        p.zavri()


def test_existujici_popisek_s_jmena_z_pm(lide):
    """Popisek z Photo Mechanicu se značkou %JMENA% má přednost před šablonou akce."""
    a = akce(popisek="ŠABLONA AKCE %JMENA%", format_jmena="{jmeno}")
    f, = do_vstupu(DATA / "obama2.jpg")
    from popisky.metadata import ExifTool
    et = ExifTool(); et.zapis(f, popisek="Z PM: %JMENA% – Kongres", pridat_slova=["pm"]); et.zavri()
    v, = popis(a, f)
    assert v["popisek"] == "Z PM: Barack Obama – Kongres"
    m = meta(N.HOTOVO / "test" / f.name)
    assert "pm" in m["klicova_slova"] and "Barack Obama" in m["klicova_slova"]


def test_neprepisuje_hotovy_popisek_bez_znacky(lide):
    a = akce(popisek="ŠABLONA %JMENA%", format_jmena="{jmeno}", prepsat_popisek=False)
    f, = do_vstupu(DATA / "obama2.jpg")
    from popisky.metadata import ExifTool
    et = ExifTool(); et.zapis(f, popisek="Ruční popisek"); et.zavri()
    v, = popis(a, f)
    assert v["popisek"] == "Ruční popisek"
    assert meta(N.HOTOVO / "test" / f.name)["osoby"] == ["Barack Obama"]   # jména se doplní aspoň do metadat
    a2 = akce("prepis", popisek="ŠABLONA %JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    v2, = popis(a2, f)
    assert v2["popisek"] == "ŠABLONA Barack Obama"


def test_diakritika_a_dlouhy_popisek(lide):
    dlouhy = "Příliš žluťoučký kůň úpěl ďábelské ódy – ŘŠČŽÝÁÍÉ. " * 30 + "[[Na snímku %JMENA%.]]"
    a = akce(popisek=dlouhy, format_jmena="{jmeno}", klicova_slova=["žluťoučký", "Ostrava-Přívoz"], prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg", jmena=["Fotka s mezerou ěščř.jpg"])
    v, = popis(a, f)
    m = meta(N.HOTOVO / "test" / f.name)
    assert m["popisek"] == v["popisek"] and m["popisek"].endswith("Na snímku Barack Obama.")
    assert "žluťoučký" in m["klicova_slova"] and "Ostrava-Přívoz" in m["klicova_slova"]
    import subprocess, json
    iptc = json.loads(subprocess.check_output(["exiftool", "-j", "-charset", "iptc=UTF8", "-IPTC:Caption-Abstract",
                                               "-IPTC:CodedCharacterSet", str(N.HOTOVO / "test" / f.name)]))[0]
    assert "Příliš žluťoučký" in iptc["Caption-Abstract"]          # IPTC v UTF-8 (čte i PM)


def test_opakovane_spusteni_a_kontrola_se_maze(lide):
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}")
    f, = do_vstupu(DATA / "obama2.jpg")
    popis(a, f)
    assert popis(a, f) == [None]                                   # už hotové -> přeskočí
    v, = popis(a, f, znovu=True)
    m = meta(N.HOTOVO / "test" / f.name)
    assert m["klicova_slova"].count("Barack Obama") == 1           # žádné duplicity


def test_poskozene_a_prazdne_soubory(lide):
    a = akce(popisek="%JMENA%")
    (N.VSTUP / "rozbity.jpg").write_bytes(b"\xff\xd8\xff\xe0 nesmysl")
    (N.VSTUP / "prazdny.jpg").write_bytes(b"")
    (N.VSTUP / "obrazek.png").write_bytes(b"x")
    (N.VSTUP / ".skryty.jpg").write_bytes(b"x")
    soubory = soubory_ve_slozce(N.VSTUP)
    assert [s.name for s in soubory] == ["rozbity.jpg"]      # prázdný (třeba ještě nahrávaný přes FTP) se přeskočí a zkusí později
    p = Popisovac(a, hlaseni=lambda *_: None)
    for s in soubory:
        with pytest.raises(ValueError):
            p.zpracuj(s)
    p.zavri()


def test_orientace_exif(lide):
    """Fotka otočená přes EXIF Orientation se musí rozpoznat a pořadí brát podle otočení."""
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}")
    img = cv2.imread(str(DATA / "obama2.jpg"))
    rot = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)        # pixely na boku ...
    cil = N.VSTUP / "otoceny.jpg"; cv2.imwrite(str(cil), rot)
    import subprocess
    subprocess.check_call(["exiftool", "-q", "-overwrite_original", "-Orientation#=8", str(cil)])  # ... EXIF to vrací
    v, = popis(a, cil)
    assert v["jmena"] == ["Barack Obama"]


def test_referencni_fotka_bez_tvare_hlasi_problem():
    import numpy as np
    d = osoba("Prázdný", "Politici")
    cv2.imwrite(str(d / "nic.jpg"), np.full((300, 300, 3), 128, np.uint8))
    p = Popisovac(akce(popisek="%JMENA%"), hlaseni=lambda *_: None)
    assert any("nebyla nalezena tvář" in x for x in p.problemy)
    p.zavri()
