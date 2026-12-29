"""Audit 8 Z – importy a exporty: Code Replacements z PM (BOM, CRLF, středník/čárka, kódování), soupiska CSV
(tabulátor, UTF-16), soupiska ze zápisu (značka GK, brankář z vedlejšího sloupce), šablona popisku z PM / z popsané fotky."""
import base64, json, shutil, subprocess, urllib.request, urllib.error
import pytest
from conftest import N, DATA, hlavicky_aplikace
from popisky import kody as K, zapis as Z, pm, server
from popisky.databaze import nacti_soupisku


def _kody():
    return {k: [(o["kod"], o["jmeno"], o["post"]) for o in v["osoby"]] for k, v in K.nacti().items()}


# ---------------------------------------------------------------- Code Replacements
def test_cr_s_bom_a_crlf():
    """Soubor uložený ve Windows (Poznámkový blok): BOM na začátku a CRLF. BOM dřív skončil v kódu prvního
    hráče (předpona „\\ufeffv“) a z jednoho klubu byly dva."""
    r = K.import_kodu("\ufeffv1\tJan Novák\r\nv2\tPetr Černý\r\n", "Vítkovice.txt")
    assert [(x["klub"], x["predpona"], x["hracu"]) for x in r] == [("Vítkovice", "v", 2)]
    assert _kody() == {"Vítkovice": [("v1", "Jan Novák", ""), ("v2", "Petr Černý", "")]}
    assert not any("\ufeff" in p.name for p in N.SOUPISKY.glob("*.csv"))


def test_cr_se_strednikem_nebo_carkou():
    """Soupiska z Excelu (kód;text;klub, kód,text) se dřív celá tiše zahodila. Hlavička se přeskočí."""
    r = K.import_kodu('Kód;Text;Klub\r\nv1;brankář Jan Novák z Vítkovic;HC Vítkovice\r\n"v2";"Petr Černý";HC Vítkovice\r\n', "x.csv")
    assert [(x["klub"], x["hracu"]) for x in r] == [("HC Vítkovice", 2)]
    assert _kody()["HC Vítkovice"] == [("v1", "Jan Novák", "brankář"), ("v2", "Petr Černý", "")]
    r = K.import_kodu("t1,Karel Dvořák\nt2,Ivan Hašek, ml.\n", "Třinec.csv")
    assert [(x["klub"], x["hracu"]) for x in r] == [("Třinec", 2)]
    assert nacti_soupisku(N.SOUPISKY / "Třinec.csv") == [("1", "Karel Dvořák", ""), ("2", "Ivan Hašek, ml.", "")]


@pytest.fixture
def url(monkeypatch):
    monkeypatch.setattr(server, "_otevri", lambda *a: None)
    monkeypatch.setattr(server, "_ukaz_soubor", lambda *a: None)
    srv, port = server.spust_server(0)
    yield f"http://127.0.0.1:{port}"
    srv.shutdown()


def _post(url, cesta, data):
    req = urllib.request.Request(url + cesta, json.dumps(data).encode(), hlavicky_aplikace())
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


@pytest.mark.parametrize("kodovani", ["cp1250", "utf-16", "utf-8-sig"])
def test_cr_v_kodovani_windows(url, kodovani):
    """Okno posílá soubor jako bajty a kódování pozná server. Dřív ho četl prohlížeč vždy jako UTF-8, takže
    soubor z Windows (cp1250) dal „Jan Nov�k“ a takové jméno se uložilo do databáze."""
    text = "V1\tbrankář Jan Novák z Vítkovic\r\nV2\tPetr Černý z Vítkovic\r\nVT\ttrenér Karel Šťastný z Vítkovic\r\n"
    k, r = _post(url, "/api/import_kody", {"nazev_souboru": "HC Vítkovice.txt",
                                           "data": base64.b64encode(text.encode(kodovani)).decode()})
    assert k == 200, r
    assert _kody() == {"HC Vítkovice": [("V1", "Jan Novák", "brankář"), ("V2", "Petr Černý", ""),
                                        ("VT", "Karel Šťastný", "trenér")]}
    html = (N.PROGRAM / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'api("/api/import_kody",{nazev_souboru:f.nazev,data:f.data})' in html


# ---------------------------------------------------------------- soupiska CSV
@pytest.mark.parametrize("obsah", [
    "cislo\tjmeno\tpost\n1\tJan Novák\tbrankář\n2\tPetr Černý, ml.\t\n".encode("utf-8"),
    "1;Jan Novák;brankář\r\n2;Petr Černý, ml.\r\n".encode("utf-16"),
    "1;Jan Novák;brankář\r\n2;Petr Černý, ml.\r\n".encode("utf-16-le"),
])
def test_soupiska_csv_tabulator_a_utf16(obsah):
    """Soupiska klubu v databaze/soupisky: kopie z tabulky (tabulátor) nebo Excel „Unicode text“ (UTF-16)
    dřív daly prázdnou soupisku – klub bez hráčů."""
    N.SOUPISKY.mkdir(parents=True, exist_ok=True)
    p = N.SOUPISKY / "Klub.csv"
    p.write_bytes(obsah)
    assert nacti_soupisku(p) == [("1", "Jan Novák", "brankář"), ("2", "Petr Černý, ml.", "")]


# ---------------------------------------------------------------- soupiska ze zápisu
def _slova(radky):
    out = []
    for x, y, text in radky:
        for w in text.split():
            sir = 0.009 * len(w)
            out.append({"t": w, "x0": x, "y0": y, "x1": x + sir, "y1": y + 0.012, "p": 0})
            x += sir + 0.008
    return out


def test_zapis_znacka_gk_a_brankar_ze_sousedniho_sloupce():
    """Hokejový zápis „1 NOVÁK Jan GK“: GK se dřív přilepilo ke jménu („Jan Novák Gk“) a brankářem se stal
    hráč domácích, vedle kterého je v řádku brankář hostů."""
    L = [(0.05, 0.10, "Domácí HC Kometa Brno"), (0.55, 0.10, "Hosté HC Oceláři Třinec"),
         (0.05, 0.17, "1 NOVÁK Jan GK"), (0.55, 0.17, "30 KRÁL Petr GK"),
         (0.05, 0.20, "12 SVOBODA Adam"), (0.55, 0.20, "31 HORÁK Ivan GK"),
         (0.05, 0.40, "Trenér Pavel Trnka"), (0.55, 0.40, "Trenér Zdeněk Moták"), (0.05, 0.60, "Střelci")]
    A, B = Z.navrh(_slova(L))["tymy"]
    a = {o["cislo"]: (o["jmeno"], o["post"]) for o in A["lide"] if o["cislo"]}
    b = {o["cislo"]: (o["jmeno"], o["post"]) for o in B["lide"] if o["cislo"]}
    assert a == {"1": ("Jan Novák", "brankář"), "12": ("Adam Svoboda", "")}
    assert b == {"30": ("Petr Král", "brankář"), "31": ("Ivan Horák", "brankář")}


def test_zapis_facr_slozene_prijmeni_sloupce_a_datum():
    """Zápis FAČR: „De Azevedo“ je celé příjmení, funkce z vedlejšího sloupce nepatří ke jménu trenéra, platí den zápasu
    (ne datum tisku) a pořadí jmen se pozná i s nečitelnou hlavičkou „Příjmení a jméno“."""
    hraci = ["De Vzorek Karel Jan (LS)", "Novák Jan (K) (LS)", "Svoboda Adam (LS)", "Dvořák Petr (LS)", "Černý Ivan (LS)"]
    L = [(0.05, 0.04, "09.08.2021 15:02"), (0.05, 0.07, "Den: 01.08.2021 16:00"),
         (0.05, 0.10, "Domácí FC Vzor Brno"), (0.55, 0.10, "Hosté FC Ukázka Zlín"),
         (0.05, 0.15, "Hráči domácí"), (0.55, 0.15, "Hráči hosté")]
    L += [(0.05, 0.18 + i * 0.03, f"{i + 1} {j}") for i, j in enumerate(hraci)] + [(0.55, 0.18, "7 Malý Ota (LS)")]
    L += [(0.05, 0.50, "Funkcionáři a pořadatelé domácí"), (0.55, 0.50, "Funkcionáři a pořadatelé hosté"),
          (0.05, 0.54, "Trenér brankářů Beránek Vít"), (0.55, 0.54, "Technický doprovod Molek Michal")]
    n = Z.navrh(_slova(L))
    lide = [o["jmeno"] for o in n["tymy"][0]["lide"]]
    assert lide == ["Karel Jan De Vzorek", "Jan Novák", "Adam Svoboda", "Petr Dvořák", "Ivan Černý", "Vít Beránek"], lide
    assert n["info"]["datum"] == "1.8.2021"


# ---------------------------------------------------------------- šablona popisku
def test_sablona_na_snimku_s_dvojteckou():
    r = pm.preved_popisek("Akce, Ostrava. Na snímku: Jméno Příjmení (strana).")
    assert r["popisek"] == "Akce, Ostrava. [[Na snímku: %JMENA%.]]" and r["format_jmena"] == "{jmeno} ({strana})"


@pytest.mark.skipif(not shutil.which("exiftool"), reason="bez exiftoolu")
def test_sablona_z_popsane_fotky(tmp_path):
    """Import popisku z fotky popsané v PM: jména za „Na snímku (zleva)“ (podle Person Shown) se dřív nechala
    v šabloně napevno – každá další fotka by měla v popisku stejné dva lidi."""
    from popisky.metadata import ExifTool
    f = tmp_path / "popsana.jpg"
    shutil.copy(DATA / "obama.jpg", f)
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-charset", "iptc=UTF8",
                    "-XMP-dc:Description=Hokej, Ostrava, 12. října 2026. Na snímku (zleva) Jan Novák (brankář) a Petr Svoboda (trenér). Foto: Deník",
                    "-XMP-iptcExt:PersonInImage=Jan Novák", "-XMP-iptcExt:PersonInImage=Petr Svoboda",
                    "-XMP-photoshop:City=Ostrava", "-EXIF:DateTimeOriginal=2026:10:12 19:00:00", str(f)], check=True)
    et = ExifTool()
    try:
        r = pm.import_sablony(f, et)
    finally:
        et.zavri()
    assert r["popisek"] == "Hokej, %MESTO%, %DATUM%. [[Na snímku %JMENA%.]] Foto: Deník", r
    assert r["format_jmena"] == "{jmeno} ({popis})" and r["zleva"] == "(zleva)"
    # jiný text ve větě „Na snímku…“ zůstane, jak je
    assert pm.preved_popisek("Na snímku je Jan Novák při oslavě.", None, ["Jan Novák"])["popisek"] == \
        "Na snímku je Jan Novák při oslavě."


def test_zapis_nahradnici_pod_nadpisem_patri_k_tymu():
    """Zápis s nadpisem „Náhradníci“ v seznamu týmu: dřív se tím soupiska týmu ukončila – náhradníci
    i trenéři pod nimi chyběli."""
    L = [(0.05, 0.10, "Domácí FK Kladno"), (0.55, 0.10, "Hosté SK Zlín"),
         (0.05, 0.17, "1 NOVÁK Jan"), (0.55, 0.17, "30 KRÁL Petr"),
         (0.05, 0.23, "Náhradníci"), (0.55, 0.23, "Náhradníci"),
         (0.05, 0.26, "16 MALÝ Ota"), (0.55, 0.26, "18 VELKÝ Ivo"),
         (0.05, 0.40, "Trenér Pavel Trnka"), (0.55, 0.40, "Trenér Zdeněk Moták"), (0.05, 0.60, "Střelci")]
    A, B = Z.navrh(_slova(L))["tymy"]
    assert [(o["cislo"], o["jmeno"]) for o in A["lide"]] == [("1", "Jan Novák"), ("16", "Ota Malý"), ("", "Pavel Trnka")]
    assert [(o["cislo"], o["jmeno"]) for o in B["lide"]] == [("18", "Ivo Velký"), ("30", "Petr Král"), ("", "Zdeněk Moták")]


@pytest.mark.skipif(not shutil.which("node"), reason="bez node")
def test_fotky_podle_nazvu_cislo_na_konci(tmp_path):
    """Přidat fotky podle názvů: „Novak_Jan_34.jpg“ (číslo na konci, např. z webu klubu) dřív číslo ztratil;
    kopie „Jan Novák 2.jpg“ / „Jan_Novák-2.jpg“ číslo dresu nejsou."""
    html = (N.PROGRAM / "ui" / "index.html").read_text(encoding="utf-8")
    kod = html[html.index("function fpjRozeber"):html.index("function fpjKlic")]
    js = tmp_path / "t.js"
    js.write_text(kod + "\nconsole.log(JSON.stringify(['34_Jan_Novak.JPG','Novak_Jan_34.jpg','Jan Novák 2.jpg',"
                  "'Jan_Novák-2.jpg','IMG_1234.jpg'].map(fpjRozeber)))", encoding="utf-8")
    r = json.loads(subprocess.run(["node", str(js)], capture_output=True, text=True, check=True).stdout)
    assert [x["cislo"] for x in r] == ["34", "34", "", "", ""]
    assert r[1]["zbytek"] == "Novak_Jan"
