"""Audit 2 B (23. 12. 2026): integrita místní databáze – smazaná osoba v záznamech Kontroly, naučené tváře při
souběžném učení, kolize jmen s trenéry z kódů PM, titulní fotka po sloučení / zmenšení, export a soupisky."""
import json
import shutil
import zipfile
from pathlib import Path
from conftest import N, DATA, osoba
from popisky import sprava as S, kontrola as K, sdileni
from popisky.databaze import Databaze, normalizuj, nacti_soupisku


def _zaznam(zid, subjekty, **kw):
    N.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    foto = N.VSTUP / f"{zid}.jpg"
    shutil.copy(DATA / "two_people.jpg", foto)
    z = {"cesta": str(foto), "soubor": foto.name, "akce": "test", "nanecisto": True, "sablona": "Na snímku %JMENA%.",
         "subjekty": subjekty, **kw}
    (N.ZAZNAMY / f"{zid}.json").write_text(json.dumps(z), encoding="utf-8")
    return foto


def test_smazana_osoba_nezustane_v_zaznamech_kontroly():
    """Smazaná osoba zůstávala v záznamech Kontroly pod vnitřním klíčem (malá písmena) – po další úpravě fotky
    v Kontrole se do popisku zapsalo „jan novák“ místo jména (nebo smazaný člověk dál)."""
    osoba("Jan Novák", "Hokej", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    _zaznam("z1", [{"x": 10, "b": [10, 10, 50, 50], "osoba": normalizuj("Jan Novák"), "hlavni": True, "rucne": True},
                   {"x": 90, "b": [90, 10, 50, 50], "osoba": normalizuj("Joe Biden"), "hlavni": True}],
            z_popisku=[normalizuj("Jan Novák")], nauceno=[normalizuj("Jan Novák")])
    S.smaz_osoby(["Jan Novák"])
    z = K.nacti("z1")
    assert normalizuj("Jan Novák") not in json.dumps(z, ensure_ascii=False), z
    s0 = sorted(z["subjekty"], key=lambda s: s["x"])[0]
    assert not s0.get("osoba") and s0.get("problem"), s0           # tvář je zase neznámá – fotograf ji určí znovu
    K._prepis_fotku(z, None)
    assert z["popisek"] == "Na snímku Joe Biden.", z["popisek"]
    assert "jan novák" not in (z.get("slova") or []), z.get("slova")
    d = K.detail("z1")
    assert all(s["osoba"] != normalizuj("Jan Novák") for s in d["subjekty"]), d["subjekty"]


def test_uceni_neprepise_zapomenutou_tvar_starou_galerii(monkeypatch):
    """Učení (na pozadí, minuty) si galerii naučených otisků načte na začátku a na konci ji celou uloží.
    Co se mezitím změnilo (Zapomenout tvář, sloučení dat kolegy, přejmenování), přepsalo zpět – zapomenutý
    otisk se tiše vrátil (není vidět, nejde smazat) až do dalšího spuštění."""
    import cv2
    from popisky.databaze import uloz_vyrez, nacti_naucene
    from popisky import kompakt, zpracovani
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    k = normalizuj("Joe Biden")
    for f in ("biden.jpg", "obama.jpg"):
        img = cv2.resize(cv2.imread(str(DATA / f)), (112, 112))
        uloz_vyrez(k, "plus", img)
    S._prepocitej_naucene(k)
    assert len(nacti_naucene()[k]["plus"]) == 2
    vid = S.naucene_osoby("Joe Biden")["plus"][0]
    puvodni = kompakt.smaz_stare_zaznamy

    def behem_uceni(dnu):                         # učení už má galerii načtenou – fotograf teď zapomene tvář
        S.zapomen_vyrez("Joe Biden", "plus", vid)
        return puvodni(dnu)
    monkeypatch.setattr(kompakt, "smaz_stare_zaznamy", behem_uceni)
    zpracovani.naucit(hlaseni=lambda *_: None)
    assert len(S.naucene_osoby("Joe Biden")["plus"]) == 1
    assert len(nacti_naucene()[k]["plus"]) == 1, "zapomenutý otisk se vrátil"


def test_prejmenovani_na_trenera_z_kodu_je_kolize():
    """Trenér (jen v kódech PM, bez složky a soupisky) je v databázi – přejmenování jiné osoby na jeho jméno
    je kolize (dřív se obě osoby potichu slily v jednu, u kolegů pak oprava provedla sloučení)."""
    from popisky.kody import nacti, uloz
    import pytest
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n10;Jan Hrac;\n", encoding="utf-8")
    uloz({"HC Test": {"pripona": "", "osoby": [{"kod": "TT", "cislo": "", "jmeno": "Karel Trener", "post": "trenér", "pm": ""}]}})
    osoba("Petr Jiny", "Hokej", DATA / "obama.jpg")
    assert Databaze().osoba("Karel Trener") is not None
    with pytest.raises(S.Chyba):
        S.uloz_osobu("Petr Jiny", {"jmeno": "Karel Trener"}, cast=["jmeno"])
    assert S._slozka_osoby("Petr Jiny") is not None
    assert [o["jmeno"] for o in nacti()["HC Test"]["osoby"]] == ["Karel Trener"]


def test_smazani_skupiny_smaze_i_titulni_fotky():
    osoba("Pavel Pryc", "Skupina Smaz", DATA / "obama.jpg", DATA / "obama2.jpg")
    S.nastav_titulni("Pavel Pryc", "1.jpg")
    S.smaz_skupinu("Skupina Smaz")
    assert normalizuj("Pavel Pryc") not in S.nacti_titulni()
    osoba("Pavel Pryc", "Politici", DATA / "biden.jpg", DATA / "obama_small.jpg")   # jiný člověk, stejné jméno
    o = Databaze().osoba("Pavel Pryc")
    assert S.titulni_foto(normalizuj("Pavel Pryc"), o)[0] == "0.jpg"


def test_slouceni_zachova_titulni_fotku_zdroje():
    """Titulní fotka zdroje se při sloučení přejmenuje (cíl má fotku se stejným názvem) – volba šla na cizí fotku."""
    osoba("Ondra Dvojnik", "Politici", DATA / "biden.jpg")
    osoba("Ondrej Dvojnik", "Politici", DATA / "obama.jpg")
    S.nastav_titulni("Ondra Dvojnik", "0.jpg")                        # biden
    S.slouc_osoby("Ondra Dvojnik", "Ondrej Dvojnik")
    o = Databaze().osoba("Ondrej Dvojnik")
    f, _v = S.titulni_foto(normalizuj("Ondrej Dvojnik"), o)
    assert (Path(o.slozka) / f).read_bytes() == (DATA / "biden.jpg").read_bytes(), f


def test_zmenseni_fotky_zachova_titulni():
    from popisky import kompakt
    d = osoba("Joe Biden", "Politici", DATA / "obama.jpg")
    shutil.copy(DATA / "alex-lacamoire.png", d / "titulni.png")
    S.nastav_titulni("Joe Biden", "titulni.png")
    novy = kompakt.zmensi(d / "titulni.png")
    assert novy.name == "titulni.jpg"
    o = Databaze().osoba("Joe Biden")
    assert S.titulni_foto(normalizuj("Joe Biden"), o)[0] == "titulni.jpg"


def test_export_stejny_nazev_jpg_a_png_neztrati_fotku():
    """0.jpg a 0.png u jedné osoby se v balíčku pro kolegy uložily obě jako 0.jpg – jedna se ztratila."""
    d = osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    shutil.copy(DATA / "alex-lacamoire.png", d / "0.png")
    cil, pocty = sdileni.export_databaze(cil_slozka=N.MEZIPAMET, nazev="t.zip")
    with zipfile.ZipFile(cil) as z:
        jmena = [n for n in z.namelist() if n.startswith("tvare/Politici/Joe Biden/") and n.endswith(".jpg")]
    assert len(jmena) == 2 and len(set(jmena)) == 2, jmena


def test_strednik_ve_jmenu_nerozbije_soupisku():
    """Soupiska je CSV se středníkem – jméno / funkce se středníkem rozdělila řádek (jméno „Jan“, funkce „ Novák“)."""
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n", encoding="utf-8")
    S.uloz_osobu(None, {"jmeno": "Jan; Novák", "klub": "HC Test", "cislo": "7", "skupina": "Hokej"})
    hraci = nacti_soupisku(N.SOUPISKY / "HC Test.csv")
    assert [(c, normalizuj(j)) for c, j, _p in hraci] == [("7", normalizuj(S._slozka_osoby("Jan; Novák").name))], hraci
    assert Databaze().osoba(S._slozka_osoby("Jan; Novák").name).klub == "HC Test"


def test_smazani_skupiny_s_presunem_prepise_akce_a_sport_klubu():
    """Smazání skupiny s přesunem lidí do jiné: akce i sport klubů dál ukazovaly na smazanou skupinu – akce pak
    své lidi „nečekala“ (poznávala je jen při velmi jisté shodě) a klub ztratil sport."""
    from conftest import akce
    from popisky import sporty as SPT
    osoba("Jan Novak", "Hokej 2025", DATA / "obama.jpg")
    S.vytvor_skupinu("Hokej")
    S.vytvor_klub("HC Test")
    S.nastav_sport_klubu("HC Test", "Hokej 2025")
    akce("zapas", skupiny=["Hokej 2025"])
    S.smaz_skupinu("Hokej 2025", presunout_do="Hokej")
    assert Databaze().osoba("Jan Novak").skupina == "Hokej"
    assert N.nacti_akci(N.AKCE / "zapas.txt").skupiny == ["Hokej"]
    assert SPT.sport_klubu("HC Test")[0] == "Hokej"


def test_prerusene_prejmenovani_se_pri_startu_vrati():
    """Pád programu uprostřed přejmenování nechal „Jan Novak.presun“ (v Databázi jako osoba s tímto jménem)
    a „HC Test.presun.tmp“ (klub zmizel)."""
    d = osoba("Jan Novak", "Hokej", DATA / "obama.jpg")
    d.rename(d.with_name("Jan Novak.presun"))
    g = osoba("Karel Stary", "Politici", DATA / "biden.jpg").parent
    g.rename(g.with_name("Politici.presun"))
    (N.SOUPISKY / "HC Test.presun.tmp").write_text("cislo;jmeno;post\n10;Jan Novak;\n", encoding="utf-8")
    S.dokonci_presuny()
    db = Databaze()
    assert {o.jmeno for o in db.osoby.values()} == {"Jan Novak", "Karel Stary"}, sorted(db.osoby)
    assert db.osoba("Jan Novak").klub == "HC Test" and db.osoba("Karel Stary").skupina == "Politici"


def test_dlouhy_nazev_fotky_se_prida():
    """Název fotky delší než 120 znaků se zkrátil i s příponou → „Podporované jsou fotky JPG a PNG“."""
    osoba("Jan Novak", "Hokej", DATA / "obama.jpg")
    nazev = "23_Jan_Novak_" + "x" * 150 + ".JPG"
    jm = S.pridej_fotku("Jan Novak", nazev, (DATA / "biden.jpg").read_bytes())
    assert jm.lower().endswith(".jpg") and len(jm) <= 90, jm


def test_skupina_kolegy_jinym_zapisem_nezalozi_druhou():
    """Kolega má skupinu „Atletika – Mladez“ bez diakritiky, já „Atletika – Mládež“: nová osoba od něj šla do nové
    skupiny (do restartu dvě skupiny, Databáze i filtr skupin je ukazovaly zvlášť)."""
    import io
    S.vytvor_skupinu("Atletika Mládež")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": sdileni.FORMAT, "verze": 1}))
        z.writestr("tvare/Atletika Mladez/Jana Bezkyne/osoba.txt", "")
        z.writestr("tvare/Atletika Mladez/Jana Bezkyne/0.jpg", (DATA / "obama.jpg").read_bytes())
    p = N.MEZIPAMET / "kolega.zip"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(buf.getvalue())
    sdileni.sloucit(p, provest=True)
    assert Databaze().osoba("Jana Bezkyne").skupina == "Atletika Mládež"
    assert not (N.TVARE / "Atletika Mladez").exists()
