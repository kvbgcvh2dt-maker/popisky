"""Úspora místa: malé výřezy tváří, zápis bez kopií, malé záznamy, float16 otisky, úklid."""
import json, os, pickle, shutil, time
import cv2, numpy as np, pytest
from conftest import N, DATA, osoba, akce, do_vstupu, meta
from popisky import kompakt, sprava as S
from popisky.zpracovani import Popisovac, naucit
from popisky.databaze import nacti_naucene, uloz_naucene


def obr_45mpx(cil, zdroj=DATA / "obama.jpg"):
    img = cv2.resize(cv2.imread(str(zdroj)), (5504, 8256), interpolation=cv2.INTER_CUBIC)   # Nikon Z8 na výšku
    cv2.imwrite(str(cil), img, [cv2.IMWRITE_JPEG_QUALITY, 95]); return cil


def zpracuj(a, f, **kw):
    p = Popisovac(a, hlaseni=lambda *_: None, **{k: v for k, v in kw.items() if k == "na_miste"})
    try:
        return p.zpracuj(f, znovu=kw.get("znovu", False))
    finally:
        p.zavri()


def test_originaly_v_databazi_se_zmensi_na_vyrez_tvare():
    d = N.TVARE / "Politici" / "Barack Obama"; d.mkdir(parents=True)
    velka = obr_45mpx(d / "originál z foťáku.jpg")
    shutil.copy(DATA / "alex-lacamoire.png", d / "png fotka.png")
    pred = kompakt.velikost(d)
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    assert zpracuj(a, f)["jmena"] == ["Barack Obama"]
    soubory = sorted(d.iterdir())
    assert [x.suffix for x in soubory] == [".jpg", ".jpg"]               # PNG převeden
    for x in soubory:
        img = cv2.imread(str(x))
        assert max(img.shape[:2]) <= 400 and x.stat().st_size < 80_000
    po = kompakt.velikost(d)
    assert po < pred / 50, (pred, po)
    # po zmenšení rozpoznávání funguje dál (otisky se přepočítají z výřezu)
    shutil.rmtree(N.MEZIPAMET)
    assert zpracuj(a, f, znovu=True)["jmena"] == ["Barack Obama"]


def test_zmenseni_lze_vypnout():
    N.nastav_hodnotu("ZMENSOVAT_FOTKY", "ne")
    d = N.TVARE / "Politici" / "Barack Obama"; d.mkdir(parents=True)
    velka = obr_45mpx(d / "a.jpg"); vel = velka.stat().st_size
    Popisovac(akce(popisek="%JMENA%"), hlaseni=lambda *_: None).zavri()
    assert velka.stat().st_size == vel


def test_pridani_fotky_pres_aplikaci_se_zmensi():
    p = N.VSTUP / "x.jpg"; obr_45mpx(p)
    jm = S.pridej_fotku("Barack Obama", "IMG_0001.JPG", p.read_bytes(), skupina="Politici")
    soubor = N.TVARE / "Politici" / "Barack Obama" / jm
    assert soubor.stat().st_size < 80_000


def test_zapis_primo_do_fotek_bez_kopii():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    v = zpracuj(a, f, na_miste=True)
    assert v["jmena"] == ["Barack Obama"] and v["cesta"] == str(f)
    assert meta(f)["popisek"] == "Barack Obama"                         # zapsáno do originálu
    assert [x.name for x in (N.HOTOVO / "test").iterdir()] == ["_prehled.csv"]   # žádné kopie fotek
    assert zpracuj(a, f, na_miste=True) is None                         # podruhé přeskočí
    assert zpracuj(a, f, na_miste=True, znovu=True)["jmena"] == ["Barack Obama"]
    assert meta(f)["klicova_slova"].count("Barack Obama") == 1
    # obrazová data se nezměnila – mění se jen metadata
    assert np.array_equal(cv2.imread(str(f)), cv2.imread(str(DATA / "obama2.jpg")))


def test_uceni_funguje_i_bez_kopii():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    (N.TVARE / "Politici" / "Joe Biden").mkdir(parents=True)
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg")
    zpracuj(a, f, na_miste=True)
    from popisky.metadata import ExifTool
    et = ExifTool(); et.zapis(f, popisek="Na snímku zleva Barack Obama a Joe Biden."); et.zavri()
    st = naucit(hlaseni=lambda *_: None)
    assert st["opraveno"] == 1
    f2, = do_vstupu(DATA / "biden.jpg")
    assert zpracuj(a, f2, na_miste=True)["jmena"] == ["Joe Biden"]
    # přesunutá / smazaná fotka učení neshodí
    f.unlink()
    naucit(hlaseni=lambda *_: None)


def test_zaznamy_jsou_male_a_bez_lidi_v_pozadi():
    from conftest import DL
    a = akce(popisek="%JMENA%", prepsat_popisek=True)
    f, = do_vstupu(DL / "t1.jpg") if (DL / "t1.jpg").exists() else do_vstupu(DATA / "two_people.jpg")
    zpracuj(a, f, na_miste=True)
    zp, = N.ZAZNAMY.glob("*.json")
    z = json.loads(zp.read_text())
    assert zp.stat().st_size < 5000, zp.stat().st_size                 # 6 osob i s rámečky < 5 kB
    assert all(s["e"] is None or len(s["e"]) < 400 for s in z["subjekty"])


def test_stare_zaznamy_ve_starem_formatu_jdou_naucit():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce(popisek="%JMENA%", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    zpracuj(a, f)                                                       # režim s kopiemi
    zp, = N.ZAZNAMY.glob("*.json")
    z = json.loads(zp.read_text())
    from popisky.zpracovani import emb_dekod
    for s in z["subjekty"]:                                            # převeď na starý formát (seznam čísel, bez cesty)
        s["emb"] = emb_dekod(s.pop("e")).tolist()
    z.pop("cesta"); z.pop("v")
    zp.write_text(json.dumps(z))
    assert naucit(hlaseni=lambda *_: None)["potvrzeno"] == 1


def test_naucena_galerie_je_float16_a_mala():
    rng = np.random.default_rng(1)
    g = {}
    for i in range(200):                                                # 200 lidí × 300 otisků = plná galerie
        e = rng.normal(size=(300, 128)).astype(np.float32)
        e /= np.linalg.norm(e, axis=1, keepdims=True)
        g[f"osoba {i}"] = {"jmeno": f"Osoba {i}", "plus": list(e), "minus": []}
    uloz_naucene(g)
    from popisky.databaze import galerie_soubor
    vel = galerie_soubor().stat().st_size
    assert vel < 17_000_000, vel                                        # 60 000 otisků < 17 MB
    g2 = nacti_naucene()
    a, b = g["osoba 5"]["plus"][7], g2["osoba 5"]["plus"][7]
    assert b.dtype == np.float32 and float(a @ b) > 0.9999               # přesnost zůstala


def test_mazani_starych_zaznamu():
    N.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    for i in range(5):
        p = N.ZAZNAMY / f"{i}.json"; p.write_text("{}")
        if i < 3:
            stare = time.time() - 200 * 86400; os.utime(p, (stare, stare))
    assert kompakt.smaz_stare_zaznamy(90) == 3 and len(list(N.ZAZNAMY.glob("*.json"))) == 2


def test_zmensit_vse_a_kos():
    d = N.TVARE / "Politici" / "Barack Obama"; d.mkdir(parents=True)
    obr_45mpx(d / "a.jpg"); obr_45mpx(d / "b.jpg", DATA / "obama2.jpg")
    pred = kompakt.prehled_velikosti()["tvare"]
    pocet, usetreno = kompakt.zmensi_vse()
    assert pocet == 2 and usetreno > pred * 0.95
    assert kompakt.zmensi_vse() == (0, 0)                                 # podruhé nic
    S.smaz_osoby(["Barack Obama"])
    assert kompakt.prehled_velikosti()["kos"] > 0
    kompakt.vysypat_kos()
    assert kompakt.prehled_velikosti()["kos"] == 0


def test_odhad_velikosti_pro_1000_lidi():
    """10 výřezů tváří na člověka: odhad pro 1000 lidí musí být v řádu stovek MB, ne GB."""
    d = N.TVARE / "Politici" / "Barack Obama"; d.mkdir(parents=True)
    for i, z in enumerate((DATA / "obama.jpg", DATA / "obama2.jpg", DATA / "biden.jpg")):
        obr_45mpx(d / f"{i}.jpg", z)
    kompakt.zmensi_vse()
    prumer = kompakt.velikost(d) / 3
    odhad_1000 = prumer * 10 * 1000
    print(f"\n   průměrný výřez {prumer/1000:.0f} kB → 1000 lidí × 10 fotek ≈ {odhad_1000/1e6:.0f} MB")
    assert odhad_1000 < 600e6


def test_popsat_znovu_na_miste_pouzije_puvodni_sablonu():
    """Šablona %JMENA% z Photo Mechanicu je po prvním zápisu pryč – „Popsat znovu“ použije tu z minulého zápisu."""
    from popisky.metadata import ExifTool
    (N.TVARE / "Politici").mkdir(parents=True, exist_ok=True)
    a = akce(popisek="", format_jmena="{jmeno}")
    f, = do_vstupu(DATA / "obama2.jpg")
    et = ExifTool(); et.zapis(f, popisek="[[Na snímku %JMENA% v Ostravě.]] Foto LK"); et.zavri()
    v1 = zpracuj(a, f, na_miste=True)
    
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    v2 = zpracuj(a, f, na_miste=True, znovu=True)
    
    assert meta(f)["popisek"] == "Na snímku Barack Obama v Ostravě. Foto LK"
    # třetí běh: osoba přejmenovaná / jiná -> staré jméno z klíčových slov zmizí
    shutil.move(str(N.TVARE / "Politici" / "Barack Obama"), str(N.TVARE / "Politici" / "Barack H. Obama"))
    v3 = zpracuj(a, f, na_miste=True, znovu=True)
    m = meta(f)
    assert m["popisek"] == "Na snímku Barack H. Obama v Ostravě. Foto LK"
    assert "Barack Obama" not in m["klicova_slova"] and "Barack H. Obama" in m["klicova_slova"]
    # fotograf popisek sám přepsal -> program ho nepřepíše
    et = ExifTool(); et.zapis(f, popisek="Vlastní text"); et.zavri()
    zpracuj(a, f, na_miste=True, znovu=True)
    assert meta(f)["popisek"] == "Vlastní text"
