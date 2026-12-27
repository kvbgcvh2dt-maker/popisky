"""2.9.2 – přejmenování a smazání popisků v aplikaci."""
import json, shutil, urllib.error, urllib.request
import pytest
from conftest import N, DATA, akce, do_vstupu, hlavicky_aplikace, meta, osoba
from popisky import kontrola as K, popisky_sprava as PS, server, zaloha as Z
from popisky.zpracovani import Popisovac, soubor_barev


def _popis(a, foto):
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        return p.zpracuj(foto)
    finally:
        p.zavri()


def test_prejmenovani_prevede_vsechno():
    a = akce("Starý", popisek="Ostrava. %JMENA%", format_jmena="{popis} {jmeno}", tymy=[])
    foto = do_vstupu(DATA / "obama.jpg")[0]
    _popis(a, foto)
    hotova = N.HOTOVO / "Starý" / "obama.jpg"
    pred = hotova.read_bytes()
    N.nastav_hodnotu("OBLIBENE_POPISKY", json.dumps(["Jiný", "Starý"], ensure_ascii=False))
    server.KONCEPT.parent.mkdir(parents=True, exist_ok=True)
    server.KONCEPT.write_text(json.dumps({"zaklad": "Starý", "data": {"nazev": "Starý", "popisek": "x"}}), encoding="utf-8")
    N.MEZIPAMET.mkdir(parents=True, exist_ok=True)
    soubor_barev("Starý").write_text("{}")
    assert len(K.seznam("Starý")) == 1
    assert PS.prejmenuj("Starý", " Nový: název ") == "Nový název"
    assert [p.stem for p in N.seznam_akci()] == ["Nový název"]
    b = N.nacti_akci(N.AKCE / "Nový název.txt")
    assert b.popisek == a.popisek and b.format_jmena == a.format_jmena
    assert not K.seznam("Starý") and len(K.seznam("Nový název")) == 1      # fotky v Kontrole jdou s popiskem
    assert hotova.read_bytes() == pred                                     # fotek se nic nedotklo
    assert json.loads(N.nacti_nastaveni()["OBLIBENE_POPISKY"]) == ["Jiný", "Nový název"]
    k = json.loads(server.KONCEPT.read_text(encoding="utf-8"))
    assert k["zaklad"] == k["data"]["nazev"] == "Nový název"
    assert soubor_barev("Nový název").exists() and not soubor_barev("Starý").exists()


def test_prejmenovani_neprepise_jiny_a_zvladne_velikost_pismen():
    akce("Zápas", popisek="jedna"); akce("Druhý", popisek="dva")
    for cil in ("Druhý", "druhý", "", "///", ".skryty"):
        with pytest.raises(ValueError):
            PS.prejmenuj("Zápas", cil)
    with pytest.raises(ValueError):
        PS.prejmenuj("Zápas", "x" * 400)
    with pytest.raises(ValueError):
        PS.prejmenuj("../nastaveni", "x")
    assert {p.stem for p in N.AKCE.iterdir()} == {"Zápas", "Druhý"}
    assert PS.prejmenuj("Zápas", "ZÁPAS") == "ZÁPAS"
    assert N.nacti_akci(N.AKCE / "ZÁPAS.txt").popisek == "jedna"


def test_smazani_jde_vratit_a_kontrola_dal_zna_tvar_jmen():
    """Fotka čeká v Kontrole, popisek je smazaný: jméno se musí dopsat i s funkcí, jako by tam popisek pořád byl."""
    osoba("Barack Obama", "Politici", DATA / "obama2.jpg", popis="prezident")
    a = akce("Tisk", popisek="Praha. %JMENA% dnes.", format_jmena="{popis} {jmeno}", zleva="")
    _popis(a, do_vstupu(DATA / "biden.jpg")[0])
    zid = K.seznam("Tisk")[0]["id"]
    PS.smaz("Tisk")
    assert not N.seznam_akci() and PS.smazane() == ["Tisk"]
    hotova = N.HOTOVO / "Tisk" / "biden.jpg"
    assert hotova.is_file()
    z = K.nacti(zid)
    assert K._akce_zaznamu(z).format_jmena == "{popis} {jmeno}"
    z["subjekty"][0].update(osoba="barack obama", hlavni=True, rucne=True, problem="")
    K._prepis_fotku(z, hotova)
    assert "prezident Barack Obama" in meta(hotova)["popisek"]
    PS.obnov("Tisk")
    assert N.nacti_akci(N.AKCE / "Tisk.txt").popisek == a.popisek and not PS.smazane()


def test_obnova_neprepise_novy_popisek_a_zaloha_nic_neztrati():
    akce("A", popisek="stary"); PS.smaz("A"); akce("A", popisek="novy")
    with pytest.raises(ValueError):
        PS.obnov("A")
    assert N.nacti_akci(N.AKCE / "A.txt").popisek == "novy" and PS.smazane() == ["A"]
    from popisky import sablony
    zal, _n = Z.zalohuj()
    sablony.uloz("Moje", {"popisek": "x"})
    Z.obnov(zal)
    assert PS.smazane() == ["A"] and [s["nazev"] for s in sablony.seznam()] == ["Moje"]


def _stranka(pw, port):
    b = pw.webkit.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
    chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
    pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(1000)
    return b, pg, chyby


def test_okno_popisky():
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    for n in ("Alfa", "Beta", "Gama"):
        akce(n, popisek=n + " %JMENA%")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b, pg, chyby = _stranka(pw, port)
            nazvy = lambda: sorted(p.stem for p in N.seznam_akci() if not p.stem.startswith("Vzor"))
            radek = lambda n: pg.locator("#dlgPopisky .sab-radek").filter(has=pg.get_by_text(n, exact=True))
            pg.evaluate("kresliAkceVyber('Beta')")
            pg.click("#btnPopisky"); pg.wait_for_selector("#dlgPopisky .sab-radek")
            assert pg.inner_text("#dlg .btns .pri") == "Zavřít"          # smazání není hlavní tlačítko
            radek("Beta").get_by_role("button", name="Přejmenovat").click()
            pg.fill("#dlgPopisky input", "Alfa"); pg.keyboard.press("Enter"); pg.wait_for_timeout(500)
            assert nazvy() == ["Alfa", "Beta", "Gama"] and "už existuje" in pg.inner_text("#dlg")
            pg.fill("#dlgPopisky input", "Delta"); pg.keyboard.press("Enter"); pg.wait_for_timeout(600)
            assert nazvy() == ["Alfa", "Delta", "Gama"] and pg.input_value("#selAkce") == "Delta"
            smaz = radek("Gama").locator("button.dng"); smaz.click(); pg.wait_for_timeout(200)
            assert nazvy() == ["Alfa", "Delta", "Gama"]                  # první kliknutí se jen zeptá
            radek("Gama").get_by_role("button", name="Opravdu smazat?").click(); pg.wait_for_timeout(600)
            assert nazvy() == ["Alfa", "Delta"]
            pg.click("#dlgPopisky details[data-k=smazane] summary"); radek("Gama").get_by_role("button", name="Vrátit").click(); pg.wait_for_timeout(600)
            assert nazvy() == ["Alfa", "Delta", "Gama"]
            pg.click("#dlg .btns .pri")
            # Upravit popisek → jiný název: program se zeptá
            for tlac, ceka in (("Zrušit", ["Alfa", "Delta", "Gama"]), ("Uložit jako nový", ["Alfa", "Delta", "Epsilon", "Gama"]),
                               ("Přejmenovat", ["Alfa", "Epsilon", "Gama", "Zeta"])):
                pg.evaluate("()=>{kresliAkceVyber('Delta'); return upravAkci()}"); pg.wait_for_timeout(700)
                pg.fill("#aNazev", "Zeta" if tlac == "Přejmenovat" else "Epsilon")
                pg.click("#p-akce .ak-akce .btn.pri"); pg.wait_for_timeout(400)
                pg.locator("#dlg .btns button", has_text=tlac).click(); pg.wait_for_timeout(900)
                assert nazvy() == ceka, (tlac, nazvy())
            assert pg.input_value("#selAkce") == "Zeta"
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_behem_zpracovani_se_nemeni():
    akce("A")
    srv, port = server.spust_server(0)
    try:
        server.ULOHA.bezi = True
        for co in ("prejmenovat", "smazat"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/akce/{co}",
                                       json.dumps({"nazev": "A", "novy": "B"}).encode(), hlavicky_aplikace()))
            assert e.value.code == 409
        assert (N.AKCE / "A.txt").exists()
    finally:
        server.ULOHA.bezi = False
        srv.shutdown()
