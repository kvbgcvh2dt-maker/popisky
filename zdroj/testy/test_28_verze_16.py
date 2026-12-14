"""Verze 1.6: úklid místa, komprese záloh, statistiky, nové Učení, vzory v jazyce aplikace, další pole z XMP, vzhled, role."""
import json
import shutil
import urllib.error
import urllib.request
import zipfile

import pytest
from conftest import N, DATA, osoba, akce, do_vstupu, meta, hlavicky_aplikace
from popisky import server, uklid, statistiky as ST, uceni as U, pm, i18n
from popisky.metadata import ExifTool, platny_tag
from popisky.zpracovani import Popisovac


# ------------------------------------------------------------------ úklid a místo
def test_uklid_maze_jen_zbytecnosti():
    k = N.KOREN
    (k / "program_stara" / "modely").mkdir(parents=True)
    (k / "program_stara" / "modely" / "velky.onnx").write_bytes(b"x" * 300_000)
    (k / ".nastroje" / "exiftool" / "html").mkdir(parents=True, exist_ok=True)
    (k / ".nastroje" / "exiftool" / "html" / "a.html").write_text("x" * 1000)
    (k / ".nastroje" / "exiftool" / "lib").mkdir(parents=True, exist_ok=True)
    (k / ".nastroje" / "exiftool" / "lib" / "ok.pm").write_text("drž")
    sp = k / ".prostredi" / "lib" / "python3.12" / "site-packages"
    (sp / "numpy" / "core" / "tests").mkdir(parents=True, exist_ok=True)
    (sp / "numpy" / "core" / "tests" / "t.py").write_text("x" * 500)
    (sp / "numpy" / "core" / "x.py").write_text("drž")
    (sp / "cv2" / "data").mkdir(parents=True, exist_ok=True)
    (sp / "cv2" / "data" / "haar.xml").write_text("x" * 500)
    (sp / "cv2" / "data" / "__init__.py").write_text("drž")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    assert uklid.prehled()["uvolnitelne"] > 300_000
    # během zkoušky nové verze se předchozí verze nesmí smazat (zbytečnosti ano)
    (N.PROGRAM / ".nova_verze").write_text("")
    try:
        b1 = uklid.uklid()
        assert (k / "program_stara").exists() and not (k / ".nastroje" / "exiftool" / "html").exists() and 0 < b1 < 300_000
    finally:
        (N.PROGRAM / ".nova_verze").unlink()
    b = uklid.uklid()
    assert b >= 300_000
    assert not (k / "program_stara").exists() and not (k / ".nastroje" / "exiftool" / "html").exists()
    assert not (sp / "numpy" / "core" / "tests").exists() and not (sp / "cv2" / "data" / "haar.xml").exists()
    for drz in (k / ".nastroje" / "exiftool" / "lib" / "ok.pm", sp / "numpy" / "core" / "x.py", sp / "cv2" / "data" / "__init__.py"):
        assert drz.exists(), drz
    assert list((N.TVARE / "Politici" / "Joe Biden").glob("*.jpg"))
    shutil.rmtree(k / ".prostredi"); shutil.rmtree(k / ".nastroje")


def test_uklid_nesleduje_odkazy(tmp_path):
    venku = tmp_path / "cizi"
    venku.mkdir()
    (venku / "dulezite.txt").write_text("nesahat")
    shutil.rmtree(N.KOREN / "program_stara", ignore_errors=True)
    (N.KOREN / "program_stara").symlink_to(venku)
    try:
        uklid.uklid()
        assert (venku / "dulezite.txt").exists()
    finally:
        (N.KOREN / "program_stara").unlink()


def test_zaloha_je_komprimovana():
    from popisky import zaloha as Z
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    (N.NAUCENE / "velky.json").write_text(json.dumps({"x": ["abc" * 50] * 2000}))
    cesta, _n = Z.zalohuj()
    with zipfile.ZipFile(cesta) as z:
        typy = {i.filename.rsplit(".", 1)[-1]: i.compress_type for i in z.infolist()}
        info = {i.filename: i for i in z.infolist()}
    assert typy["jpg"] == zipfile.ZIP_STORED and typy["json"] == zipfile.ZIP_DEFLATED
    j = next(i for n, i in info.items() if n.endswith("velky.json"))
    assert j.compress_size < j.file_size / 10


# ------------------------------------------------------------------ statistiky
def test_statistiky_pocitaji_a_souhrn():
    ST.pricti(fotek_popsano=3, tvari_poznano=5)
    ST.pricti(nahrano_b=1000, stazeno_b=2000)
    ST.pricti(neexistuje=99)
    ST.uloz_ted()
    d = ST.nacti()
    t = d["tydny"][ST._tyden()]
    assert t["fotek_popsano"] == 3 and t["tvari_poznano"] == 5 and t["nahrano_b"] == 1000 and "neexistuje" not in t
    s = ST.souhrn_pro_sdileni("Lukáš")
    assert s["jmeno"] == "Lukáš" and s["celkem"]["fotek_popsano"] == 3
    # žádné názvy fotek ani popisky
    assert "popisek" not in json.dumps(s) and ".jpg" not in json.dumps(s)


def test_statistiky_prehled_z_repa_odolny():
    soubory = {
        "statistiky/A.json": {"sha": "a", "size": 100},
        "statistiky/B.json": {"sha": "b", "size": 50},
        "statistiky/zlo.json": {"sha": "z", "size": 10},
        "clenove/A/info.json": {"sha": "i", "size": 200},
        "clenove/A/cast-001.bin": {"sha": "c", "size": 5_000_000},
        "opravy/20261213T101010-abc.json": {"sha": "o", "size": 10},
        "opravy/nesmysl.json": {"sha": "o", "size": 10},
        "navrhy/x.json": {"sha": "n", "size": 10},
    }
    obsah = {
        "a": {"jmeno": "A", "verze": "1.6.0", "tydny": {ST._tyden(): {"fotek_popsano": 7, "zlo": 5, "tvari_poznano": "x"}}},
        "b": {"jmeno": "B" * 500, "tydny": "nesmysl", "celkem": {"fotek_popsano": -5}},
        "i": {"verze_programu": "1.5.0", "pocty": {"osob": 10, "fotek": 30}, "casti": [{"velikost": 5_000_000}]},
    }

    def nacti(e):
        if e["sha"] == "z":
            raise ValueError
        return obsah[e["sha"]]
    p = ST.prehled_z_repa(soubory, nacti)
    a = next(u for u in p["uzivatele"] if u["jmeno"] == "A")
    assert a["tydny"][ST._tyden()] == {"fotek_popsano": 7, "tvari_poznano": 0}
    b = next(u for u in p["uzivatele"] if u["jmeno"].startswith("B"))
    assert len(b["jmeno"]) == 60 and b["celkem"] == {"fotek_popsano": 0}
    assert p["clenove"][0]["osob"] == 10 and p["velikost_db"] == 5_000_200
    assert p["opravy_celkem"] == 1 and p["navrhu"] == 1 and len(p["tydny"]) == 12 and len(p["mesice"]) == 6


def test_statistiky_pri_popisu_a_jen_pro_spravce():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    do_vstupu(DATA / "obama2.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "obama2.jpg")
    finally:
        p.zavri()
    ST.uloz_ted()
    t = ST.nacti()["tydny"][ST._tyden()]
    assert t["fotek_popsano"] == 1 and t["tvari_poznano"] == 1
    srv, port = server.spust_server(0)
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/statistiky", headers=hlavicky_aplikace(False)))
        assert e.value.code == 403
        r = json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/role", headers=hlavicky_aplikace(False))).read())
        assert r == {"spravce": False, "hlavni": False, "oznameno": False}
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ učení
def _popsat_obamy():
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="Senát. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    do_vstupu(DATA / "obama.jpg", DATA / "obama2.jpg", DATA / "obama_small.jpg", DATA / "biden.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        for f in sorted(N.VSTUP.glob("*.jpg")):
            p.zpracuj(f)
    finally:
        p.zavri()


def test_uceni_najde_opakujici_se_neznamou_tvar_a_pojmenuje():
    _popsat_obamy()
    n = U.navrhy()
    assert n["souhrn"]["osob"] == 1
    assert len(n["nezname"]) == 1, n["nezname"]
    c = n["nezname"][0]
    assert c["fotek"] == 3 and len(c["vzorky"]) == 3
    assert U.vyrez_jpeg(*c["vzorky"][0])[:3] == b"\xff\xd8\xff"
    assert [x["jmeno"] for x in n["malo_fotek"]] == ["Joe Biden"]
    r = U.pojmenuj(c["clenove"], "Barack Obama", nova=True, data={"skupina": "Politici"})
    assert r["hotovo"] == 3 and r["chyb"] == 0
    for f in ("obama.jpg", "obama2.jpg", "obama_small.jpg"):
        m = meta(N.VSTUP / f)
        assert m["osoby"] == ["Barack Obama"] and "Na snímku Barack Obama." in m["popisek"], (f, m)
    assert U.navrhy()["nezname"] == []
    assert len(list((N.TVARE / "Politici" / "Barack Obama").glob("*.jpg"))) >= 1


def test_uceni_nevim_skryje_a_spatny_pozadavek():
    _popsat_obamy()
    c = U.navrhy()["nezname"][0]
    U.skryj(c["clenove"])
    assert U.navrhy()["nezname"] == []
    from popisky.kontrola import ChybaKontroly
    for spatne in ([], "x", [["a"]], [[1, 2, 3]], [["a", 0]] * 61):
        with pytest.raises(ChybaKontroly):
            U.pojmenuj(spatne, "X")
    with pytest.raises(ChybaKontroly):
        U.pojmenuj(c["clenove"], "   ")


def test_uceni_najde_fotky_opravene_v_pm():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    a = akce("Senát", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
    do_vstupu(DATA / "obama2.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "obama2.jpg")
    finally:
        p.zavri()
    assert U.opravene_v_pm() == []
    import os, time
    et = ExifTool()
    try:
        et.zapis(N.VSTUP / "obama2.jpg", popisek="Na snímku Joe Biden.", osoby=["Joe Biden"])
    finally:
        et.zavri()
    t = time.time() + 10
    os.utime(N.VSTUP / "obama2.jpg", (t, t))
    o = U.opravene_v_pm()
    assert len(o) == 1 and o[0]["program"] == ["Barack Obama"] and o[0]["ty"] == ["Joe Biden"]


# ------------------------------------------------------------------ jazyky
def test_vzory_se_meni_s_jazykem():
    server._dopln_vzory("cs")
    jmena = {p.name for p in N.AKCE.glob("*.txt")}
    assert {"Vzor – politika.txt", "Vzor – reportáž.txt"} <= jmena
    # uživatel si upravil hokej → ten zůstane
    a = N.nacti_akci(N.AKCE / "Vzor – hokej.txt")
    a.popisek = "Můj hokej, %DATUM%. [[Na snímku %JMENA%.]]"
    N.uloz_akci(a, N.AKCE / "Vzor – hokej.txt")
    server._dopln_vzory("hu")
    jmena = {p.name for p in N.AKCE.glob("*.txt")}
    assert "Minta – politika.txt" in jmena and "Vzor – politika.txt" not in jmena and "Vzor – hokej.txt" in jmena
    hu = N.nacti_akci(N.AKCE / "Minta – riport.txt")
    assert "A képen" in hu.popisek and hu.spojka == "és" and hu.jazyk == "hu"
    # zpět do češtiny – české vzory se vrátí, maďarské zmizí
    server._dopln_vzory("cs")
    jmena = {p.name for p in N.AKCE.glob("*.txt")}
    assert "Vzor – politika.txt" in jmena and not any(j.startswith("Minta") for j in jmena)
    # smazaný vzor se už nevrátí
    (N.AKCE / "Vzor – fotbal.txt").unlink()
    server._dopln_vzory("cs")
    assert not (N.AKCE / "Vzor – fotbal.txt").exists()


def test_vychozi_popisek_v_jazyce_a_datum_podle_popisku():
    N.nastav_hodnotu("JAZYK_POPISKU", "en")          # od 1.7.0 rozhoduje jazyk popisků, ne jazyk menu
    try:
        v = pm.muj_popisek()
        assert v["popisek"].startswith("Event description") and "Pictured" in v["popisek"] and v["spojka"] == "and"
    finally:
        N.nastav_hodnotu("JAZYK_POPISKU", "")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    a = akce("Hu", popisek="Ülés, %DATUM%. [[A képen: %JMENA%.]]", format_jmena="{jmeno}", jazyk="hu")
    do_vstupu(DATA / "obama2.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        v = p.zpracuj(N.VSTUP / "obama2.jpg")
    finally:
        p.zavri()
    import re
    assert re.search(r"Ülés, \d{4}\. \w+ \d{1,2}\.", v["popisek"]) and "A képen: Barack Obama." in v["popisek"], v["popisek"]


def test_prevod_popisku_z_pm_ve_vice_jazycich():
    r = pm.preved_popisek("Council meeting, 8 December 2026, Ostrava. Pictured: (from left) First Last (party).")
    assert r["popisek"] == "Council meeting, %DATUM%, Ostrava. [[Pictured: %JMENA%.]]" and r["format_jmena"] == "{jmeno} ({strana})"
    assert r["spojka"] == "and" and r["zleva"] == "(from left)"
    r = pm.preved_popisek("Ülés, 2026. december 8., Ostrava. A képen: (balról) Vezetéknév Keresztnév.")
    assert r["popisek"] == "Ülés, %DATUM%, Ostrava. [[A képen: %JMENA%.]]" and r["spojka"] == "és"
    r = pm.preved_popisek("Zasedání, 8. prosince 2026, Ostrava. Na snímku (zleva) Jméno Příjmení (strana).")
    assert r["popisek"] == "Zasedání, %DATUM%, Ostrava. [[Na snímku %JMENA%.]]"


# ------------------------------------------------------------------ další pole z XMP
XMP = """<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
 <rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/"
   xmlns:Iptc4xmpCore="http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/" xmlns:xmp="http://ns.adobe.com/xap/1.0/"
   photoshop:Headline="Titulek kolegy" photoshop:City="Ostrava" photoshop:TransmissionReference="ZAK-17"
   Iptc4xmpCore:Location="Poruba" xmp:CreatorTool="PM">
  <dc:description><rdf:Alt><rdf:li xml:lang="x-default">Akce, 8. prosince 2026. Na snímku (zleva) Jméno Příjmení.</rdf:li></rdf:Alt></dc:description>
  <photoshop:SupplementalCategories><rdf:Bag><rdf:li>sport</rdf:li><rdf:li>hokej</rdf:li></rdf:Bag></photoshop:SupplementalCategories>
 </rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>"""


def test_dalsi_pole_z_xmp_kolegy_a_zapis(tmp_path):
    f = tmp_path / "kolega.XMP"
    f.write_text(XMP, encoding="utf-8")
    et = ExifTool()
    try:
        r = pm.import_sablony(f, et)
    finally:
        et.zavri()
    assert r["dalsi"] == {"XMP-photoshop:Headline": "Titulek kolegy", "XMP-photoshop:TransmissionReference": "ZAK-17",
                          "XMP-iptcCore:Location": "Poruba", "XMP-photoshop:SupplementalCategories": "sport, hokej"}, r["dalsi"]
    assert r["pole"]["mesto"] == "Ostrava"          # známá pole zůstávají ve svých kolonkách
    a = akce("Kolega", popisek="Akce. [[Na snímku %JMENA%.]]", dalsi=r["dalsi"])
    assert N.nacti_akci(N.AKCE / "Kolega.txt").dalsi == r["dalsi"]
    do_vstupu(DATA / "biden.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True)
    try:
        p.zpracuj(N.VSTUP / "biden.jpg")
    finally:
        p.zavri()
    et = ExifTool()
    try:
        d = json.loads(et.spust("-j", "-G1", "-XMP-photoshop:Headline", "-IPTC:Headline", "-XMP-iptcCore:Location",
                                "-IPTC:Sub-location", "-IPTC:OriginalTransmissionReference", str(N.VSTUP / "biden.jpg")))[0]
    finally:
        et.zavri()
    assert d["XMP-photoshop:Headline"] == "Titulek kolegy" and d["IPTC:Headline"] == "Titulek kolegy"
    assert d["XMP-iptcCore:Location"] == "Poruba" and d["IPTC:Sub-location"] == "Poruba" and d["IPTC:OriginalTransmissionReference"] == "ZAK-17"
    x = pm.export_sablony(N.nacti_akci(N.AKCE / "Kolega.txt")).read_text(encoding="utf-8")
    assert 'photoshop:Headline="Titulek kolegy"' in x and 'Iptc4xmpCore:Location="Poruba"' in x and "<rdf:li>hokej</rdf:li>" in x


def test_dalsi_pole_nebezpecne_tagy_se_nezapisou():
    for spatny in ("File:FileName", "System:Directory", "XMP-photoshop:City", "XMP-dc:Description", "EXIF:Make",
                   "XMP-photoshop:Head line", "XMP-photoshop:Headline\n-FileName=x", "XMP-x:XMPToolkit", "-XMP-dc:Title", ""):
        assert not platny_tag(spatny), spatny
    assert platny_tag("XMP-photoshop:Headline") and platny_tag("XMP-iptcExt:Event")
    do_vstupu(DATA / "biden.jpg")
    et = ExifTool()
    try:
        et.zapis(N.VSTUP / "biden.jpg", dalsi={"File:FileName": "hack.jpg", "XMP-photoshop:Headline": "OK\n-FileName=hack2.jpg"})
    finally:
        et.zavri()
    assert (N.VSTUP / "biden.jpg").exists() and not list(N.VSTUP.glob("hack*"))


def test_api_popisek_s_jazykem_a_dalsimi_poli_a_vzhled():
    srv, port = server.spust_server(0)
    try:
        def post(cesta, data):
            return json.loads(urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())).read())
        post("/api/akce", {"nazev": "API", "popisek": "X <DATUM>", "jazyk": "sk",
                           "dalsi": {"XMP-photoshop:Headline": "H", "File:FileName": "zlo", "XMP-dc:Description": "zlo"}})
        a = N.nacti_akci(N.AKCE / "API.txt")
        assert a.jazyk == "sk" and a.dalsi == {"XMP-photoshop:Headline": "H"}
        post("/api/nastaveni", {"klic": "VZHLED", "hodnota": "tmavy"})
        assert N.nacti_nastaveni()["VZHLED"] == "tmavy"
        with pytest.raises(urllib.error.HTTPError):
            post("/api/nastaveni", {"klic": "VZHLED", "hodnota": "<script>"})
        r = json.loads(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/misto", headers=hlavicky_aplikace(False))).read())
        assert r["celkem"] > 0 and {x["co"] for x in r["polozky"]} >= {"program", "databaze"}
        post("/api/nastaveni", {"klic": "JAZYK", "hodnota": "en"})          # jazyk menu vzory nemění (1.7.0)
        assert not (N.AKCE / "Template – politics.txt").exists()
        post("/api/nastaveni", {"klic": "JAZYK_POPISKU", "hodnota": "en"})  # jazyk popisků ano
        assert (N.AKCE / "Template – politics.txt").exists()
    finally:
        i18n.nastav_jazyk("cs")
        srv.shutdown()
