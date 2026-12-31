"""Hokejista a fotbalista stejného jména: přestup mezi různými sporty se nenabízí, z hokejisty je samostatný člověk
„Jméno (Klub)“ a fotbalista (klub, číslo, skupina, tváře) se nezmění. Platí i pro zápis z mobilu (stejný návrh i uložení)."""
import pytest
from conftest import N, DATA, osoba
from popisky import prestupy as PR, prestupy_zapis as PZ, sporty as SP, sprava as S, zapis_kontrola as ZK
from popisky.databaze import Databaze
from popisky.kody import import_kodu, najdi_v_textu, nacti, srovnej
from test_119_prestupy_ze_zapisu import _kluby, _navrh, _soupiska, _tym, _uloz

ZAPIS = _tym("HC Olomouc", "U", ("48", "Jan Novák"), ("7", "Karel Rychlý"))


def _svet(sport_fotbal="Fotbal", sport_hokej="Hokej"):
    _soupiska("SK Sigma Olomouc", "10;Jan Novák;\n4;Petr Starý;\n", "S")
    _soupiska("HC Olomouc", "7;Karel Rychlý;\n", "U")
    for k, s in (("SK Sigma Olomouc", sport_fotbal), ("HC Olomouc", sport_hokej)):
        if s:
            S.nastav_sport_klubu(k, s)


def _soubory(slozka):
    return sorted((str(p.relative_to(slozka)), p.read_bytes()) for p in slozka.rglob("*") if p.is_file())


def test_nenabidne_se_a_vznikne_samostatny_clovek(tmp_path):
    _svet()
    osoba("Jan Novák", "Fotbal", DATA / "obama.jpg")
    tvare, sigma = _soubory(N.TVARE), S._cti_soupisku("SK Sigma Olomouc")
    assert _navrh(ZAPIS) == []
    r = _uloz(ZAPIS, cil=tmp_path / "k.txt")
    assert r["jmenovci"] == ["Jan Novák (HC Olomouc)"] and "prestupy" not in r
    assert (tmp_path / "k.txt").read_text(encoding="utf-8").splitlines() == ["U7\tKarel Rychlý", "U48\tJan Novák"]
    assert _soubory(N.TVARE) == tvare and S._cti_soupisku("SK Sigma Olomouc") == sigma
    db = Databaze()
    fotbalista, hokejista = db.osoba("Jan Novák"), db.osoba("Jan Novák (HC Olomouc)")
    assert (fotbalista.klub, fotbalista.cislo, fotbalista.skupina, len(fotbalista.reference)) == ("SK Sigma Olomouc", "10", "Fotbal", 1)
    assert (hokejista.klub, hokejista.cislo, hokejista.kod, hokejista.reference) == ("HC Olomouc", "48", "U48", [])
    assert najdi_v_textu("Na snímku Jan Novák.", db, {"HC Olomouc"}) == ["jan novák (hc olomouc)"]
    srovnej()
    assert next(o["pm"] for o in nacti()["HC Olomouc"]["osoby"] if o["cislo"] == "48") == "Jan Novák"


def test_dalsi_zapis_a_import_kodu_poznaji_hokejistu():
    _svet(); _uloz(ZAPIS)
    dalsi = _tym("HC Olomouc", "U", ("19", "Jan Novák"), ("7", "Karel Rychlý"))
    assert _navrh(dalsi) == [] and "jmenovci" not in _uloz(dalsi)
    import_kodu("U20\tJan Novak\tHC Olomouc\nU7\tKarel Rychlý\tHC Olomouc", "k.txt")
    assert _kluby("Jan Novák (HC Olomouc)") == {"HC Olomouc": "20"} and _kluby("Jan Novák") == {"SK Sigma Olomouc": "10"}
    t = {"nazev": "HC Olomouc", "pozor": [], "lide": [{"jmeno": "Jan Novák", "cislo": "", "pozor": {"typ": "cislo"}}]}
    ZK.porovnej([t])
    assert t["lide"][0]["cislo"] == "20"                                    # kontrola soupisky ho zná i bez závorky


def test_hokejista_prestoupi_v_hokeji_a_fotbalista_ne():
    _svet(); _uloz(ZAPIS)
    _soupiska("HC Hosté", "3;Ota Třetí;\n", "H"); S.nastav_sport_klubu("HC Hosté", "Hokej")
    tym = _tym("HC Hosté", "H", ("9", "Jan Novák"))
    x, = _navrh(tym)
    assert (x["jmeno"], x["duvod"], x["z"]) == ("Jan Novák (HC Olomouc)", "jmenovec", [{"klub": "HC Olomouc", "cislo": "48"}])
    _uloz(tym, ano=[]); assert _kluby("Jan Novák (HC Olomouc)") == {"HC Olomouc": "48"}
    v = _uloz(tym, ano=[x["jmeno"]])["prestupy"]
    assert _kluby("Jan Novák (HC Olomouc)") == {"HC Hosté": "9"} and _kluby("Jan Novák") == {"SK Sigma Olomouc": "10"}
    PZ.vrat(v["vratit"]); assert _kluby("Jan Novák (HC Olomouc)") == {"HC Olomouc": "48"}


def test_drive_smichany_clovek():
    """Starší verze připsaly hokejové číslo fotbalistovi: nic se samo nerozdělí a hokejový přestup ho z fotbalu nevyřadí."""
    _svet(); S._pridej_na_soupisku("HC Olomouc", "48", "Jan Novák")
    assert _navrh(ZAPIS) == [] and "jmenovci" not in _uloz(ZAPIS)
    _soupiska("HC Hosté", "3;Ota Třetí;\n", "H"); S.nastav_sport_klubu("HC Hosté", "Hokej")
    tym = _tym("HC Hosté", "H", ("9", "Jan Novák"))
    x, = _navrh(tym)
    assert ([z["klub"] for z in x["z"]], x["duvod"]) == (["HC Olomouc"], "jmenovec")
    _uloz(tym, ano=["Jan Novák"])
    d = {"id": "b" * 16, "jmeno": "Jan Novák", "z": "HC Olomouc", "do": "HC Hosté", "cislo": "9", "sport": "Hokej", "kdy": "2099-01-01T00:00:00"}
    assert not PR.proved(d) and _kluby("Jan Novák") == {"SK Sigma Olomouc": "10", "HC Hosté": "9"}


@pytest.mark.parametrize("fotbal,hokej,vybrany,duvod", [
    ("", "Hokej", "", "neznamy"), ("", "", "", "neznamy"), ("Fotbal", "", "Hokej", None), ("Fotbal", "", "", None),
    ("Házená", "", "", "neznamy"), ("Fotbal ženy", "Hokej", "", None), ("Liga mistrů", "Hokej", "", "sport"), ("Hokej", "Hokej", "", "")])
def test_kdyz_sport_neni_jasny(fotbal, hokej, vybrany, duvod):
    """None = nenabídne se. Co se nedá poznat, se nabídne nezaškrtnuté; nic se samo nepřesune."""
    _svet(fotbal, hokej)
    assert [(x["duvod"], x["zaskrtnuto"]) for x in _navrh(ZAPIS, sport=vybrany)] == ([] if duvod is None else [(duvod, not duvod)])


def test_sport_podle_hracu():
    _svet(sport_fotbal="")
    osoba("Petr Starý", "Fotbal", DATA / "obama.jpg")
    assert _navrh(ZAPIS) == []


def test_spatne_zvoleny_sport_nezalozi_cely_tym():
    jm = [f"Hráč Číslo{c}" for c in "abcdefgh"]
    _soupiska("HC Domácí", "".join(f"{i};{j};\n" for i, j in enumerate(jm, 1))); S.nastav_sport_klubu("HC Domácí", "Hokej")
    _soupiska("Nový klub", "77;Karel Rychlý;\n"); S.nastav_sport_klubu("Nový klub", "Fotbal")
    tym = _tym("Nový klub", "N", *[(str(i), j) for i, j in enumerate(jm, 1)])
    assert {(x["duvod"], x["zaskrtnuto"]) for x in _navrh(tym)} == {("hromadne", False)}
    assert "jmenovci" not in _uloz(tym, ano=[]) and len(S._cti_soupisku("Nový klub")) == 1


def test_porovnani_sportu():
    j = lambda a, b, oa=False, ob=False: SP.porovnej_sporty((a, oa), (b, ob))
    assert j("Hokej", "hokej") == "stejny" and j("Hokej", "Fotbal") == "jiny" and j("Para hokej", "Hokej") == "jiny"
    assert j("Fotbal", "Futsal") == "asi_jiny" and j("Hokej", "Hokej ženy") == "asi_jiny" and j("", "Hokej") == ""
    assert j("Házená", "Hokej", False, True) == "" and j("Fotbal", "Hokej", True, True) == "jiny"
    assert [SP.sport_z_nazvu(k) for k in ("HC Olomouc", "1. FC Slovácko", "SK Sigma Olomouc")] == ["Hokej", "Fotbal", ""]


from test_88_audit_oprav import svet  # noqa: F401,E402
from test_120_zapis_z_mobilu import gh, web, M, SCHRANKA, ZM, _kolega, _prohlizec_github, zasilka  # noqa: F401,E402


def test_schvaleni_v_mobilu(gh, monkeypatch, web):  # noqa: F811
    from playwright.sync_api import sync_playwright
    odkaz, d = _kolega(gh, monkeypatch)
    zid = zasilka(gh, SCHRANKA, M._z_b64u(d["k"]), [(DATA / "zapis_fotbal.pdf").read_bytes()])
    ZM.stahni()
    tym = ZM.pro_mobil()["cekaji"][0]["tymy"][0]
    cislo, jmeno = next((o["cislo"], o["jmeno"]) for o in tym["lide"] if o["cislo"])
    _soupiska("HC Minulý", f"41;{jmeno};\n"); _soupiska(tym["klub"], "")
    S.nastav_sport_klubu("HC Minulý", "Hokej"); S.nastav_sport_klubu(tym["klub"], "Fotbal")
    ZM.stahni()
    with sync_playwright() as p:
        b = p.webkit.launch()
        pg = b.new_context(**p.devices["iPhone 13"]).new_page()
        chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
        pg.route("https://api.github.com/**", _prohlizec_github(gh))
        pg.goto(web + "zapis.html#" + odkaz.split("#")[1])
        pg.click("[data-k]", timeout=15000); pg.wait_for_selector("#kOk")
        assert pg.locator(".prestup").count() == 0
        pg.click("#kOk"); pg.wait_for_selector("text=Mac ukládá")
        ZM.stahni()
        novy = f"{jmeno} ({tym['klub']})"
        v = list(ZM._vysledky().values())[-1]
        assert v["ok"] and v["jmenovci"] == [novy] and "nechano" not in v
        assert _kluby(jmeno) == {"HC Minulý": "41"} and _kluby(novy) == {tym["klub"]: cislo}
        pg.evaluate("""zid=>localStorage.setItem("popisky_zapis_odeslane_v1",JSON.stringify([{id:zid,kdy:Date.now(),stran:1}]))""", zid)   # poslal ho tenhle telefon
        pg.reload(); pg.wait_for_selector("text=uloženi zvlášť: " + novy, timeout=15000)
        assert not chyby, chyby
        b.close()
