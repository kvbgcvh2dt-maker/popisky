"""1.8.3: kódy z Photo Mechanicu (funkce, přípona, trenéři bez čísla), oprava starých importů,
jména v hotovém popisku, příjmení na dresu, postavy bez tváře, hledání podle kódu."""
import cv2
import numpy as np
from conftest import N, DATA, akce, osoba, meta
from popisky import kody as K, dresy

KODY = "\n".join([
    "V12\tSamuel Kňažko z Vítkovic",
    "V27\tMarek Hrivík z Vítkovic",
    "V31\tbrankář Patrik Švančara z Vítkovic",
    "V89\tJan Šír z Vítkovic",
    "VT\ttrenér Miloš Holaň z Vítkovic",
    "VAP\tasistent trenéra Radek Philipp z Vítkovic",
    "VTB\ttrenér brankářů Martin Prusek z Vítkovic",
    "V\tTomáš Tomaškovič z Vítkovic",
])


def test_rozbor_textu():
    assert K.rozeber_text("brankář Patrik Švančara z Vítkovic") == ("Patrik Švančara", "brankář", "z Vítkovic")
    assert K.rozeber_text("asistent trenéra Radek Philipp z Vítkovic") == ("Radek Philipp", "asistent trenéra", "z Vítkovic")
    assert K.rozeber_text("Trenér brankářů Martin Prusek") == ("Martin Prusek", "trenér brankářů", "")
    assert K.rozeber_text("Jan Zeman") == ("Jan Zeman", "", "")
    assert K.rozeber_text("Daniel Audette ze Kladna")[0] == "Daniel Audette"
    assert K.klic_nazvu("HC Vitkovice ridera") == K.klic_nazvu("HC Vítkovice Ridera")


def test_import_spoji_klub_a_nacte_trenery():
    from popisky.pm import import_kodu
    from popisky.databaze import Databaze, nacti_soupisku
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno;post\n11;Marek Kalus;\n12;Samuel Kňažko;\n", encoding="utf-8")
    r = import_kodu(KODY, "HC Vitkovice ridera.txt")
    assert r[0]["klub"] == "HC Vítkovice Ridera" and r[0]["spojeno"] and r[0]["bez_cisla"] == 4
    assert not (N.SOUPISKY / "HC Vitkovice ridera.csv").exists()
    hraci = {c: (j, p) for c, j, p in nacti_soupisku(N.SOUPISKY / "HC Vítkovice Ridera.csv")}
    assert hraci["11"][0] == "Marek Kalus" and hraci["31"] == ("Patrik Švančara", "brankář") and hraci["89"][0] == "Jan Šír"
    db = Databaze()
    hol = db.osoba("Miloš Holaň")
    assert hol and hol.kod == "VT" and hol.klub == "HC Vítkovice Ridera" and hol.funkce("cs") == "trenér"
    assert db.osoba("Samuel Kňažko").kod == "V12" and db.osoba("Tomáš Tomaškovič")
    assert db.osoba("Jan Šír").pm == "Jan Šír z Vítkovic"
    assert db.osoba("Marek Kalus").kod == "V11"                      # kód i pro hráče jen ze soupisky
    # formát {pm} = text přesně jako z Photo Mechanicu
    from popisky.zpracovani import formatuj_jmeno
    assert formatuj_jmeno("{pm}", db.osoba("Patrik Švančara"), "Patrik Švančara", "cs") == "brankář Patrik Švančara z Vítkovic"
    assert formatuj_jmeno("{pm}", db.osoba("Patrik Švančara"), "Patrik Švančara", "en") == "Patrik Švančara"
    assert formatuj_jmeno("<jmeno> (<kod>)", db.osoba("Jan Šír"), "Jan Šír", "cs") == "Jan Šír (V89)"
    # hledání podle kódu (seznam osob pro UI)
    from popisky import sprava as S
    p = S.prehled()
    assert next(o for o in p["osoby"] if o["jmeno"] == "Samuel Kňažko")["kod"] == "V12"
    # export zpět do Photo Mechanicu vrátí i trenéry a původní texty
    from popisky.pm import export_kodu
    txt = export_kodu([("HC Vítkovice Ridera", "V")]).read_text(encoding="utf-8")
    assert "VT\ttrenér Miloš Holaň z Vítkovic" in txt and "V31\tbrankář Patrik Švančara z Vítkovic" in txt and "V11\tMarek Kalus" in txt


def test_oprava_starych_soupisek():
    """Data z 1.8.2: klub „HC Vitkovice ridera“ se jmény „brankář X z Vítkovic“ vedle „HC Vítkovice Ridera“."""
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno;post\n11;Marek Kalus;\n", encoding="utf-8")
    (N.SOUPISKY / "HC Vitkovice ridera.csv").write_text(
        "cislo;jmeno\n11;Marek Kalus z Vítkovic\n31;brankář Patrik Švančara z Vítkovic\n38;Jakub Zbořil z Vítkovic\n", encoding="utf-8")
    from popisky.pm import uloz_zkratky
    uloz_zkratky({"HC Vitkovice ridera": "V"})
    a = akce("Hokej Vit-Kald", tymy=[("HC Vitkovice ridera", ""), ("Rytíři Kladno", "")])
    zm = K.oprav_soupisky()
    assert zm["jmena"] >= 2 and zm["kluby"] == ["HC Vitkovice ridera → HC Vítkovice Ridera"]
    from popisky.databaze import Databaze
    db = Databaze()
    assert set(db.soupisky) == {"HC Vítkovice Ridera"}
    assert {j for _c, j, _p in db.soupisky["HC Vítkovice Ridera"]} == {"Marek Kalus", "Patrik Švančara", "Jakub Zbořil"}
    assert db.osoba("Patrik Švančara").pm == "brankář Patrik Švančara z Vítkovic" and db.osoba("Jakub Zbořil").kod == "V38"
    a2 = N.nacti_akci(N.AKCE / "Hokej Vit-Kald.txt")
    assert [k for k, _ in a2.tymy] == ["HC Vítkovice Ridera", "Rytíři Kladno"]
    assert K.oprav_soupisky() == {}                                   # jen jednou


def test_jmena_a_kody_v_popisku():
    from popisky.pm import import_kodu
    from popisky.databaze import Databaze
    import_kodu(KODY, "HC Vítkovice Ridera.txt")
    db = Databaze()
    n = K.najdi_v_textu
    assert n("Zápas 27. kola extraligy. Trenér Ostravy Miloš Holaň.", db) == ["miloš holaň"]
    assert n("Zleva Jan Šír z Vítkovic a Samuel Kňažko", db) == ["jan šír", "samuel kňažko"]
    assert n("Radost =V12= po gólu, vlevo \\VT\\", db) == ["samuel kňažko", "miloš holaň"]
    assert n("Radost V12 po gólu", db) == ["samuel kňažko"]
    assert n("Ve hře a v akci", db) == []                             # obyčejná slova nejsou kódy
    assert n("MILOS HOLAN", db) == ["miloš holaň"]                    # i bez diakritiky


def _popisovac(tymy=(("HC Vítkovice Ridera", "modrá"), ("Rytíři Kladno", ""))):
    from popisky.zpracovani import Popisovac
    a = akce("Hokej Vit-Kald", tymy=list(tymy), popisek="Zápas. %JMENA%", format_jmena="{jmeno}")
    return Popisovac(a)


def test_popisek_ve_fotce_doplni_neznamou_tvar(tmp_path):
    """Fotograf napsal do popisku (kódem v PM) trenéra – program ho přiřadí jediné neznámé tváři a jméno nezahodí."""
    from popisky.pm import import_kodu
    import_kodu(KODY, "HC Vítkovice Ridera.txt")
    (N.SOUPISKY / "Rytíři Kladno.csv").write_text("cislo;jmeno\n28;Daniel Audette\n", encoding="utf-8")
    p = _popisovac()
    f = tmp_path / "KAB_0449.jpg"
    f.write_bytes((DATA / "biden.jpg").read_bytes())
    p.et.zapis(f, popisek="Zápas 27. kola. Trenér Ostravy Miloš Holaň.", osoby=[], pridat_slova=[], odebrat_slova=[], pole={})
    v = p.zpracuj(f, znovu=True, nanecisto=True)
    assert v["jmena"] == ["Miloš Holaň"] and v["typy"] == ["popisek"], v
    assert not v["kontrola"]
    # druhý člověk v popisku, kterého nejde přiřadit, v popisku zůstane taky
    p.et.zapis(f, popisek="Trenér Miloš Holaň a Jan Šír z Vítkovic", osoby=[], pridat_slova=[], odebrat_slova=[], pole={})
    v = p.zpracuj(f, znovu=True, nanecisto=True)
    assert set(v["jmena"]) == {"Miloš Holaň", "Jan Šír"}
    p.zavri()


def test_prijmeni_na_dresu_a_tym_vylucenim(monkeypatch):
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno\n28;Jan Bernovský\n4;Šimon Stránský\n", encoding="utf-8")
    (N.SOUPISKY / "Rytíři Kladno.csv").write_text("cislo;jmeno\n28;Daniel Audette\n", encoding="utf-8")
    p = _popisovac(tymy=(("HC Vítkovice Ridera", ""), ("Rytíři Kladno", "")))     # barvy neznámé
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    img = np.full((600, 400, 3), 245, np.uint8)                   # bílý dres hostů
    # číslo 28 mají oba týmy, ale na zádech je AUDETTE
    monkeypatch.setattr(dresy, "_precti_vse", lambda v, j=0.45: {"cisla": [("28", 0.9)], "slova": [("AUDETTE", 0.9), ("EASYFLYERS", 0.8)], "texty": ["AUDETTE"]})
    k, c, duvod, zdroj, _t = p.rozpoznej_dres(img, (0, 0, 400, 600))
    assert k == "daniel audette" and zdroj == "jméno na dresu"
    p.zavri()
    # bez jména: domácí mají modrou, dres je bílý -> je to druhý tým (Kladno)
    p = _popisovac()
    monkeypatch.setattr(dresy, "_precti_vse", lambda v, j=0.45: {"cisla": [("28", 0.9)], "slova": [], "texty": ["28"]})
    k, c, duvod, zdroj, _t = p.rozpoznej_dres(img, (0, 0, 400, 600))
    assert k == "daniel audette" and c == "28"
    # jen příjmení (STRÁNSKÝ, číslo zakryté)
    monkeypatch.setattr(dresy, "_precti_vse", lambda v, j=0.45: {"cisla": [], "slova": [("STRANSKY", 0.8)], "texty": []})
    assert p.rozpoznej_dres(img, (0, 0, 400, 600))[0] == "šimon stránský"
    p.zavri()


def test_postava_bez_tvare_neni_neznama_osoba(monkeypatch):
    """Postava od Apple Vision bez tváře a bez čísla (divák za sklem) se nehlásí jako neznámá osoba;
    samotná tvář bez postavy si číslo přečte z oblasti pod tváří."""
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno\n89;Jan Šír\n", encoding="utf-8")
    p = _popisovac(tymy=(("HC Vítkovice Ridera", "modrá"),))
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    img = cv2.imread(str(DATA / "biden.jpg"))
    H, W = img.shape[:2]
    monkeypatch.setattr(dresy, "_najdi_postavy", lambda i, m=1600: [(5, 5, W * 0.1, H * 0.9)])   # kraj snímku, bez tváře
    cteno = []
    def ocr(v, j=0.45):
        cteno.append(v.shape)
        return {"cisla": [("89", 0.9)] if v.shape[1] > W * 0.15 else [], "slova": [], "texty": []}
    monkeypatch.setattr(dresy, "_precti_vse", ocr)
    s = p.analyzuj(img)
    bez = [x for x in s if x["tvar"] is None]
    assert bez and not bez[0]["hlavni"] and not bez[0]["problem"]
    tv = [x for x in s if x["tvar"] is not None]
    assert tv and tv[0]["osoba"] == "jan šír" and tv[0]["typ"] == "cislo"
    p.zavri()


def test_slouceni_klubu_prejmenovanim():
    from popisky import sprava as S
    from popisky.pm import uloz_zkratky, nacti_zkratky
    from popisky.databaze import nacti_soupisku
    (N.SOUPISKY / "HC Domácí Hosté.csv").write_text("cislo;jmeno;post\n11;Marek Kalus;\n12;Samuel Kňažko;\n", encoding="utf-8")
    (N.SOUPISKY / "HC Domaci hoste.csv").write_text("cislo;jmeno\n11;Marek Kalus\n27;Marek Hrivík\n12;Jiný Hráč\n", encoding="utf-8")
    uloz_zkratky({"HC Domaci hoste": "V", "HC Domácí Hosté": "v"})
    akce("Zápas", tymy=[("HC Domaci hoste", "modrá")])
    assert S.prejmenuj_klub("HC Domaci hoste", "HC Domácí Hosté") == "HC Domácí Hosté"
    assert sorted(p.stem for p in N.SOUPISKY.glob("*.csv")) == ["HC Domácí Hosté"]
    hraci = {c: j for c, j, _ in nacti_soupisku(N.SOUPISKY / "HC Domácí Hosté.csv")}
    assert hraci == {"11": "Marek Kalus", "12": "Samuel Kňažko", "27": "Marek Hrivík"}
    from popisky.databaze import Databaze
    assert Databaze().osoba("Jiný Hráč").klub == "HC Domácí Hosté"        # obsazené číslo: zůstane v klubu bez čísla
    assert nacti_zkratky() == {"HC Domácí Hosté": "v"}
    assert [k for k, _ in N.nacti_akci(N.AKCE / "Zápas.txt").tymy] == ["HC Domácí Hosté"]
    # i obyčejná změna velkých písmen jde
    assert S.prejmenuj_klub("HC Domácí Hosté", "HC DOMÁCÍ HOSTÉ") == "HC DOMÁCÍ HOSTÉ"


def test_sjednoceni_skupin_a_stran_pri_startu():
    from popisky import sprava as S
    from popisky.databaze import cti_info
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", strana="ANO")
    osoba("Joe Biden", "Polítici", DATA / "biden.jpg", popis="prezident")       # stejný člověk ve „stejné“ skupině
    osoba("Barack Obama", "Polítici", DATA / "obama.jpg", strana="Ano")
    osoba("Jan Novák", "Starostové", DATA / "obama2.jpg", strana="ano ")
    (N.SOUPISKY / "Klub.csv").write_text("cislo;jmeno\n1;A B\n", encoding="utf-8")
    (N.SOUPISKY / "klub.csv").exists() or (N.SOUPISKY / "KLUB .csv").write_text("cislo;jmeno\n2;C D\n", encoding="utf-8")
    zm = S.sjednot_nazvy()
    assert zm
    skupiny = sorted(p.name for p in N.TVARE.iterdir() if p.is_dir())
    assert "Polítici" not in skupiny and "Politici" in skupiny or "Politici" not in skupiny
    biden = next(N.TVARE.glob("*/Joe Biden"))
    assert len([f for f in biden.iterdir() if f.suffix == ".jpg"]) == 1     # stejná fotka se nezdvojila
    assert cti_info(biden)["popisy"].get("cs") == "prezident"
    strany = {cti_info(o)["strana"] for o in N.TVARE.glob("*/*") if o.is_dir()} - {""}
    assert strany == {"ANO"}
    assert len(list(N.SOUPISKY.glob("*.csv"))) == 1
    # nová osoba s „ano“ dostane existující zápis, skupina „politici“ existující skupinu
    S.uloz_osobu(None, {"jmeno": "Petr Malý", "skupina": "politici", "strana": "ano"})
    o = next(N.TVARE.glob("*/Petr Malý"))
    assert o.parent.name.lower().startswith("pol") and len([p for p in N.TVARE.iterdir() if p.is_dir() and p.name.lower().startswith("pol")]) == 1
    assert cti_info(o)["strana"] == "ANO"


def test_slouceni_ruznych_nazvu_a_import_podle_hracu():
    from popisky import sprava as S
    from popisky.pm import import_kodu
    from popisky.databaze import nacti_soupisku
    (N.SOUPISKY / "Rytíři Kladno.csv").write_text("cislo;jmeno\n10;Adam Bareš\n28;Daniel Audette\n59;Adam Kubík\n", encoding="utf-8")
    # import ze souboru s jiným názvem: většina hráčů stejná -> spojí se s existujícím klubem
    r = import_kodu("A10\tAdam Bareš z Kladna\nA28\tDaniel Audette z Kladna\nA1\tbrankář Adam Brízgala z Kladna\n",
                    "klAdno - hokej Extraliga muži.txt")
    assert r[0]["klub"] == "Rytíři Kladno" and r[0]["spojeno"]
    assert sorted(p.stem for p in N.SOUPISKY.glob("*.csv")) == ["Rytíři Kladno"]
    # dva různé názvy stejného týmu -> návrh ke sloučení a sloučení přes rozhraní
    (N.SOUPISKY / "Vítkovice - hokej Extraliga muži (2).csv").write_text("cislo;jmeno\n11;Marek Kalus\n12;Samuel Kňažko\n89;Jan Šír\n", encoding="utf-8")
    (N.SOUPISKY / "HC Vítkovice Ridera.csv").write_text("cislo;jmeno\n11;Marek Kalus\n12;Samuel Kňažko\n27;Marek Hrivík\n", encoding="utf-8")
    p = S.prehled()
    assert ["Vítkovice - hokej Extraliga muži (2)", "HC Vítkovice Ridera", 2] in p["podobne_kluby"]
    assert not any("Rytíři Kladno" in x for x in p["podobne_kluby"])
    S.sluc_kluby("Vítkovice - hokej Extraliga muži (2)", "HC Vítkovice Ridera")
    assert {j for _c, j, _p in nacti_soupisku(N.SOUPISKY / "HC Vítkovice Ridera.csv")} == {"Marek Kalus", "Samuel Kňažko", "Marek Hrivík", "Jan Šír"}
    assert not S.prehled()["podobne_kluby"]
