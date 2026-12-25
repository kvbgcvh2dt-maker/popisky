"""Audit A – Code Replacements (CR) pro Photo Mechanic: kódy hráčů po změnách zkratky, čísla, jména, klubu,
po importu/exportu a po synchronizaci. Každý test popisuje, co by v praxi dalo ŠPATNÝ KÓD V PM nebo ŠPATNÉ JMÉNO
V POPISKU. Testy, které selhávají, dokazují chybu v současném kódu."""
import json
from collections import defaultdict

from conftest import N
from popisky import pm, kody, sprava as S, opravy as O, sporty as SPT
from popisky.databaze import Databaze, normalizuj
from popisky.zpracovani import formatuj_jmeno

KLUB = "HC Vítkovice"
CR_VIT = ("VV12\tJan Novák\tHC Vítkovice\n"
          "VV7\tbrankář Petr Malý z Vítkovic\tHC Vítkovice\n"
          "VVT\ttrenér Karel Šéf z Vítkovic\tHC Vítkovice\n")


def _cr(soubor):
    """{kód: [texty]} z CR souboru (bez komentářů)."""
    d = defaultdict(list)
    for r in soubor.read_text(encoding="utf-8").splitlines():
        if not r.strip() or r.startswith("//"):
            continue
        sl = r.split("\t")
        d[sl[0]].append(sl[1])
    return d


def _cr_klubu(klub=KLUB):
    pm.obnov_cr()
    return _cr(pm.CR_SLOZKA / "Kluby" / f"{klub} – code replacements.txt")


def _vsechny_cr():
    return {f.name: _cr(f) for f in list(pm.CR_SLOZKA.glob("*.txt")) + list((pm.CR_SLOZKA / "Kluby").glob("*.txt"))}


def _zaloz():
    pm.import_kodu(CR_VIT, "Vitkovice.txt")
    S.nastav_sport_klubu(KLUB, "Hokej")
    assert pm.nacti_zkratky()[KLUB] == "VV"


# ------------------------------------------------------------------ 1) změna zkratky
def test_zmena_zkratky_hrac_s_cislem_ok():
    """Kontrola: hráči s číslem po změně VV → VIT (tohle funguje)."""
    _zaloz()
    z = pm.nacti_zkratky(); z[KLUB] = "VIT"; pm.uloz_zkratky(z)
    cr = _cr_klubu()
    assert cr["VIT12"] == ["Jan Novák"] and "VV12" not in cr
    assert Databaze().osoba("Jan Novák").kod == "VIT12"


def test_zmena_zkratky_trener_dostane_novou_predponu():
    """VV → VIT: trenér zůstane v CR jako \\VVT\\ a v popisku {kod} = VVT. Když pak jiný klub dostane zkratku VV
    (nebo se zkratka vrátí), PM nahradí VVT trenérem cizího klubu / starým kódem."""
    _zaloz()
    z = pm.nacti_zkratky(); z[KLUB] = "VIT"; pm.uloz_zkratky(z)
    cr = _cr_klubu()
    stare = [k for k in cr if k.startswith("VV")]
    assert not stare, f"v CR zůstaly kódy se starou zkratkou: {stare}"
    assert Databaze().osoba("Karel Šéf").kod.startswith("VIT")


# ------------------------------------------------------------------ 2) stejné zkratky
def test_stejna_zkratka_ve_stejnem_sportu_v_souboru_sportu():
    """Dva hokejové kluby se zkratkou O: automatický soubor „Hokej“ obsahuje O12 dvakrát (PM vezme jednoho –
    v popisku pak může být hráč druhého klubu). Soubor by neměl obsahovat dvojí kód (nebo by měl být vynechán
    / označen); Kvalita to sice hlásí, ale automatický soubor se tiše přepíše dvojím záznamem."""
    pm.import_kodu("O12\tJan Prvni\tHC Olomouc\n", "a.txt")
    pm.import_kodu("O12\tKarel Druhy\tHC Opava\n", "b.txt")
    S.nastav_sport_klubu("HC Olomouc", "Hokej"); S.nastav_sport_klubu("HC Opava", "Hokej")
    pm.obnov_cr()
    hokej = _cr(pm.CR_SLOZKA / "Hokej – code replacements.txt")
    assert len(hokej["O12"]) == 1, hokej["O12"]


def test_stejna_zkratka_ruzne_sporty_oddelene():
    """Kontrola (funguje): O hokej + O fotbal jsou v různých souborech sportů."""
    pm.import_kodu("O12\tJan Prvni\tHC Olomouc\n", "a.txt")
    pm.import_kodu("O12\tKarel Druhy\tSK Olomouc\n", "b.txt")
    S.nastav_sport_klubu("HC Olomouc", "Hokej"); S.nastav_sport_klubu("SK Olomouc", "Fotbal")
    pm.obnov_cr()
    assert _cr(pm.CR_SLOZKA / "Hokej – code replacements.txt")["O12"] == ["Jan Prvni"]
    assert _cr(pm.CR_SLOZKA / "Fotbal – code replacements.txt")["O12"] == ["Karel Druhy"]


# ------------------------------------------------------------------ 3) změna čísla
def test_zmena_cisla_rucne_hrac_z_importu():
    """Hráč z importu CR (je v .kody.json s číslem 12) dostane v Databázi číslo 34. Soupiska má 34, ale
    .kody.json dál 12 → CR exportuje VV12 Jan Novák, v popisku {kod}=VV12 a \\VV34\\ nikoho nenajde."""
    _zaloz()
    S.uloz_osobu("Jan Novák", {"klub": KLUB, "cislo": "34"}, cast=("klub", "cislo"))
    cr = _cr_klubu()
    assert cr.get("VV34") == ["Jan Novák"], dict(cr)
    assert "VV12" not in cr, dict(cr)
    assert Databaze().osoba("Jan Novák").kod == "VV34"


def test_zmena_cisla_uvolnene_cislo_noveho_hrace_dvoji_kod():
    """Po změně 12 → 34 dostane číslo 12 nový hráč: CR pak obsahuje VV12 dvakrát (Novák i nový hráč)."""
    _zaloz()
    S.uloz_osobu("Jan Novák", {"klub": KLUB, "cislo": "34"}, cast=("klub", "cislo"))
    S.uloz_osobu(None, {"jmeno": "Ota Nový", "klub": KLUB, "cislo": "12", "skupina": ""})
    cr = _cr_klubu()
    assert cr["VV12"] == ["Ota Nový z Vítkovic"], dict(cr)     # audit 8 Z: text jako u spoluhráčů z PM


def test_zmena_cisla_importem_fotek():
    """34_Jan_Novák.jpg → op cisla_z_importu: stejný problém jako ruční změna."""
    _zaloz()
    zm, ch = S.cisla_z_importu([{"jmeno": "Jan Novák", "cislo": "34"}])
    assert zm == ["Jan Novák"] and not ch
    cr = _cr_klubu()
    assert cr.get("VV34") == ["Jan Novák"] and "VV12" not in cr, dict(cr)


def test_zmena_cisla_od_kolegy_oprava_dres():
    """Kolega změní číslo (oprava typu „dres“ přijde synchronizací): soupiska se změní, .kody.json ne."""
    _zaloz()
    O._proved_strukturu("dres", {"klub": KLUB, "hraci": [["Jan Novák", "34"]]})
    cr = _cr_klubu()
    assert cr.get("VV34") == ["Jan Novák"] and "VV12" not in cr, dict(cr)


def test_oprava_dres_obsazene_cislo():
    """Kolega dá Novákovi 34, ale u mě 34 už má jiný hráč → soupiska má dvakrát 34, CR dvakrát VV34."""
    pm.import_kodu("VV12\tJan Novák\tHC Vítkovice\n", "a.txt")
    S.uloz_osobu(None, {"jmeno": "Ota Nový", "klub": KLUB, "cislo": "34", "skupina": ""})
    O._proved_strukturu("dres", {"klub": KLUB, "hraci": [["Jan Novák", "34"]]})
    cisla = [c for c, _j, _p in S._cti_soupisku(KLUB)]
    assert cisla.count("34") <= 1, S._cti_soupisku(KLUB)


def test_trener_dostane_cislo():
    """Trenér z CR (VVT, bez čísla) dostane číslo 5 (hrající trenér / omyl v importu): v CR zůstane jen VVT,
    kód VV5 chybí (hráč je v soupisce, ale export ho přeskočí, protože je v .kody.json)."""
    _zaloz()
    S.uloz_osobu("Karel Šéf", {"klub": KLUB, "cislo": "5"}, cast=("klub", "cislo"))
    cr = _cr_klubu()
    assert "VV5" in cr, dict(cr)
    assert Databaze().osoba("Karel Šéf").kod == "VV5"


# ------------------------------------------------------------------ 4) přejmenování, sloučení, smazání
def test_prejmenovani_hrace_z_importu_text_pm():
    """Hráč z CR „brankář Petr Malý z Vítkovic“ se přejmenuje na „Petr Malík“: v .kody.json se změní jen jmeno,
    text pm zůstane starý → CR exportuje VV7 = „brankář Petr Malý…“ a formát {pm} v popisku píše staré jméno."""
    _zaloz()
    S.uloz_osobu("Petr Malý", {"jmeno": "Petr Malík"}, cast=("jmeno",))
    cr = _cr_klubu()
    assert all("Malý" not in t for t in cr["VV7"]), cr["VV7"]
    o = Databaze().osoba("Petr Malík")
    assert "Malý" not in formatuj_jmeno("{pm}", o, o.jmeno, "cs")


def test_slouceni_osob_z_importu():
    """Osoba z CR „Jan Novák“ se sloučí do „Jan Novak“ (duplicita): soupiska se převede, ale v .kody.json
    zůstane Jan Novák → v databázi se znovu objeví (bez fotek) a CR obsahuje oba."""
    pm.import_kodu("VV12\tJan Novák\tHC Vítkovice\n", "a.txt")
    d = N.TVARE / "Hokej" / "Jan Novak"; d.mkdir(parents=True)
    S.slouc_osoby("Jan Novák", "Jan Novak")
    db = Databaze()
    assert db.osoba("Jan Novák") is None, "sloučená osoba se vrátila z .kody.json"
    cr = _cr_klubu()
    assert cr["VV12"] == ["Jan Novak"], dict(cr)


def test_smazani_klubu_bez_hracu_nechava_klub_a_kody():
    """Smazání klubu (bez hráčů): .kody.json a zkratka zůstanou → lidé z importu mají dál klub „HC Vítkovice“
    (do popisku {klub} jde smazaný klub) a \\VV12\\ v popisku dál najde hráče."""
    _zaloz()
    S.smaz_klub(KLUB, False)
    db = Databaze()
    s_klubem = [o.jmeno for o in db.osoby.values() if o.klub == KLUB]
    assert not s_klubem, s_klubem
    assert KLUB not in pm.nacti_zkratky()


def test_smazany_klub_znovu_zalozeny_vrati_stare_lidi():
    """Klub smažu (i s hráči) a založím znovu stejný název: trenér ze starých kódů je zpět v CR."""
    _zaloz()
    S.smaz_klub(KLUB, True)
    S.vytvor_klub(KLUB, "Hokej")
    z = pm.nacti_zkratky(); z[KLUB] = "VV"; pm.uloz_zkratky(z)
    cr = _cr_klubu()
    assert not cr, dict(cr)


def test_slouceni_klubu_vytlaceny_hrac_z_importu_dvoji_kod():
    """Sloučení A → B, oba mají č. 12; hráč A je z importu CR (.kody.json s číslem 12): má zůstat v klubu bez čísla,
    ale v .kody.json mu zůstane číslo 12 → CR B obsahuje B12 dvakrát a databáze mu dá kód B12."""
    pm.import_kodu("A12\tJan Prvni\tKlub A\n", "a.txt")
    pm.import_kodu("B12\tKarel Druhy\tKlub B\n", "b.txt")
    S.sluc_kluby("Klub A", "Klub B")
    cr = _cr_klubu("Klub B")
    assert cr["B12"] == ["Karel Druhy"], dict(cr)
    assert Databaze().osoba("Jan Prvni").kod != "B12"


def test_prejmenovani_klubu_cr_soubory():
    """Kontrola (funguje): přejmenovaný klub – starý CR soubor zmizí, nový má stejné kódy."""
    _zaloz()
    pm.obnov_cr()
    S.prejmenuj_klub(KLUB, "HC Vítkovice Ridera")
    cr = _cr_klubu("HC Vítkovice Ridera")
    assert cr["VV12"] == ["Jan Novák"] and "VVT" in cr
    assert not (pm.CR_SLOZKA / "Kluby" / f"{KLUB} – code replacements.txt").exists()


def test_prestup_kody_cr():
    """Kontrola (funguje): přestup hráče z importu do jiného klubu – kód starého klubu zmizí."""
    _zaloz()
    S.vytvor_klub("HC Olomouc", "Hokej"); z = pm.nacti_zkratky(); z["HC Olomouc"] = "O"; pm.uloz_zkratky(z)
    S.uloz_osobu("Petr Malý", {"klub": "HC Olomouc", "cislo": "30"}, cast=("klub", "cislo"))
    assert "VV7" not in _cr_klubu()
    assert _cr_klubu("HC Olomouc")["O30"] == ["Petr Malý"]


# ------------------------------------------------------------------ 5) import ↔ export
def _stav():
    return (json.dumps(kody.nacti(), sort_keys=True, ensure_ascii=False),
            sorted(S._cti_soupisku(KLUB)), pm.nacti_zkratky().get(KLUB),
            sorted((o.jmeno, o.klub, o.cislo, o.kod) for o in Databaze().osoby.values()))


def test_import_export_import_neztrati_trenera_bez_kodu():
    """Trenér přidaný v Databázi (bez čísla, s funkcí) nemá kód → export ho vynechá → zpětný import CR souboru
    PŘEPÍŠE celý záznam klubu v .kody.json a trenér z klubu zmizí."""
    _zaloz()
    S.uloz_osobu(None, {"jmeno": "Eva Asistentka", "klub": KLUB, "popis": "asistentka trenéra", "skupina": "Hokej"})
    assert Databaze().osoba("Eva Asistentka").klub == KLUB
    text = (pm.CR_SLOZKA / "Kluby" / f"{KLUB} – code replacements.txt")
    _cr_klubu()
    pm.import_kodu(text.read_text(encoding="utf-8"), text.name)
    assert Databaze().osoba("Eva Asistentka").klub == KLUB


def test_import_casti_soupisky_neztrati_ostatni_lidi_bez_cisla():
    """Import CR jen s novým hráčem do existujícího klubu: trenér VVT (z dřívějšího importu) z klubu zmizí,
    protože import nahradí celý seznam osob klubu v .kody.json."""
    _zaloz()
    pm.import_kodu("VV40\tNový Hráč\tHC Vítkovice\n", "doplnek.txt")
    o = Databaze().osoba("Karel Šéf")
    assert o is not None and o.klub == KLUB and o.kod == "VVT"


def test_import_export_import_idempotentni():
    """Import → export → import: data se nemají změnit (soupiska, kódy, zkratka, osoby)."""
    _zaloz()
    S.uloz_osobu(None, {"jmeno": "Ota Nový", "klub": KLUB, "cislo": "20", "skupina": ""})
    _cr_klubu()
    pred = _stav()
    f = pm.CR_SLOZKA / "Kluby" / f"{KLUB} – code replacements.txt"
    prvni = f.read_text(encoding="utf-8")
    pm.import_kodu(prvni, f.name)
    po = _stav()
    assert pred[1:] == po[1:], (pred[1:], po[1:])
    _cr_klubu()
    assert sorted(f.read_text(encoding="utf-8").splitlines()) == sorted(prvni.splitlines())


def test_import_bez_diakritiky_nezdvoji_hrace():
    """Soupiska má „12;Jan Novák“ (s fotkami), CR z PM má „V12 Jan Novak“ (bez diakritiky): import Nováka ze
    soupisky vytlačí a založí nového člověka „Jan Novak“ bez fotek → popisek píše „Novak“, tvář Nováka je bez klubu."""
    (N.SOUPISKY / "HC Test.csv").write_text("cislo;jmeno;post\n12;Jan Novák;\n", encoding="utf-8")
    d = N.TVARE / "Hokej" / "Jan Novák"; d.mkdir(parents=True)
    pm.import_kodu("V12\tJan Novak\tHC Test\n", "t.txt")
    db = Databaze()
    lide = sorted(o.jmeno for o in db.osoby.values())
    assert lide == ["Jan Novák"], lide
    assert db.osoba("Jan Novák").klub == "HC Test"


def test_import_cizi_zkratky_prepise_moji_tise():
    """Import CR souboru s předponou V do klubu, který má zkratku VIT: zkratka se tiše změní na V (bez opravy
    pro kolegy) – můj CR pak má V12, kolegové VIT12; navíc V už může mít jiný klub stejného sportu."""
    _zaloz()
    z = pm.nacti_zkratky(); z[KLUB] = "VIT"; pm.uloz_zkratky(z)
    pm.import_kodu("V40\tNový Hráč\tHC Vítkovice\n", "doplnek.txt")
    assert pm.nacti_zkratky()[KLUB] == "VIT"


# ------------------------------------------------------------------ 6) bez čísla
def test_hrac_bez_cisla_z_importu_fotek_pak_dostane_cislo():
    """Hráč založený importem fotek bez čísla (jde do .kody.json bez kódu), pak číslo 34: kód VV34 v CR je."""
    _zaloz()
    zal, _ = S.zaloz_z_importu([{"jmeno": "Adam Bez", "klub": KLUB}])
    assert zal == ["Adam Bez"]
    assert Databaze().osoba("Adam Bez").kod == ""
    S.uloz_osobu("Adam Bez", {"klub": KLUB, "cislo": "34"}, cast=("klub", "cislo"))
    cr = _cr_klubu()
    assert cr["VV34"] == ["Adam Bez z Vítkovic"]     # audit 8 Z: text jako u spoluhráčů z PM
    zaz = [o for o in kody.nacti()[KLUB]["osoby"] if o["jmeno"] == "Adam Bez"]
    assert not zaz or zaz[0].get("cislo") == "34", zaz      # nezůstane „bez čísla“


# ------------------------------------------------------------------ 7) synchronizace (balíček kolegy)
def test_kolega_ma_stare_cislo_v_kodech():
    """Já hráče založím ručně (jen soupiska, č. 34); kolega ho má z importu CR s č. 12 a pošle kody.json.
    Sloučení dat kolegy doplní do mých kódů záznam s č. 12 → můj CR exportuje VV12 místo VV34."""
    import zipfile
    S.vytvor_klub(KLUB, "Hokej"); z = pm.nacti_zkratky(); z[KLUB] = "VV"; pm.uloz_zkratky(z)
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "klub": KLUB, "cislo": "34", "skupina": ""})
    from popisky import sdileni as SD
    import tempfile, pathlib
    tmp = pathlib.Path(tempfile.mkdtemp()) / "kolega.zip"
    with zipfile.ZipFile(tmp, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format": SD.FORMAT, "verze": 1}))
        zf.writestr(f"soupisky/{KLUB}.csv", "cislo;jmeno;post\n12;Jan Novák;\n")
        zf.writestr("kody.json", json.dumps({KLUB: {"pripona": "", "osoby": [
            {"kod": "VV12", "cislo": "12", "jmeno": "Jan Novák", "post": "", "pm": "Jan Novák"}]}}, ensure_ascii=False))
    SD.sloucit(tmp, provest=True)
    cr = _cr_klubu()
    assert cr.get("VV34") == ["Jan Novák"] and "VV12" not in cr, dict(cr)


# ------------------------------------------------------------------ doplňky
def test_kod_v_popisku_po_zmene_cisla():
    """Fotograf napíše do popisku v PM \\VV34\\ (nové číslo) – Popisky (jména z popisku) hráče nenajdou,
    zato \\VV12\\ (staré číslo) ho najde."""
    _zaloz()
    S.uloz_osobu("Jan Novák", {"klub": KLUB, "cislo": "34"}, cast=("klub", "cislo"))
    db = Databaze()
    assert kody.najdi_v_textu("Útočník \\VV34\\ slaví gól.", db) == [normalizuj("Jan Novák")]
    assert kody.najdi_v_textu("Útočník \\VV12\\ slaví gól.", db) == []


def test_smazani_klubu_i_s_hraci_necha_trenera():
    """Smazat klub „i s hráči“: hráči ze soupisky zmizí, trenér z .kody.json (bez čísla) zůstane v databázi
    s klubem, který už neexistuje, a vrátí se do CR, když klub znovu založím."""
    _zaloz()
    S.smaz_klub(KLUB, True)
    assert Databaze().osoba("Karel Šéf") is None


def test_zmena_zkratky_pres_server_obnovi_cr():
    """Kontrola (funguje): změna zkratky v Databázi (op zkratka_klubu) přepíše automatické CR do pár sekund."""
    import time, urllib.request
    from popisky import server
    from conftest import hlavicky_aplikace
    _zaloz()
    pm.obnov_cr()
    srv, port = server.spust_server(0)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/sprava", method="POST",
                                     data=json.dumps({"op": "zkratka_klubu", "klub": KLUB, "zkratka": "VIT"}).encode(),
                                     headers=hlavicky_aplikace())
        urllib.request.urlopen(req).read()
        f = pm.CR_SLOZKA / "Kluby" / f"{KLUB} – code replacements.txt"
        for _ in range(80):
            if "VIT12" in f.read_text(encoding="utf-8"):
                break
            time.sleep(0.1)
        assert "VIT12\tJan Novák" in f.read_text(encoding="utf-8")
        assert "VIT12\tJan Novák" in (pm.CR_SLOZKA / "Hokej – code replacements.txt").read_text(encoding="utf-8")
    finally:
        srv.shutdown()
