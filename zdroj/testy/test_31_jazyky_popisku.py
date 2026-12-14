"""1.7.0: jazyk programu ≠ jazyk popisků; funkce a jména osob v jazykových verzích, které se ve sdílené databázi nemíchají."""
import json
import shutil
import urllib.request
import zipfile

import pytest
from conftest import N, DATA, osoba, akce, hlavicky_aplikace
from popisky import server, sprava as S
from popisky.databaze import Databaze, cti_info, odhad_jazyka, rozeber_info, sluc_info, text_info
from popisky.sdileni import export_databaze, sloucit as import_databaze
from popisky.zpracovani import chybejici_funkce, formatuj_jmeno


def _api(port, cesta, data=None):
    if data is None:
        return json.loads(urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{port}{cesta}", headers=hlavicky_aplikace(False))).read())
    return json.loads(urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}{cesta}", json.dumps(data).encode(), hlavicky_aplikace())).read())


@pytest.fixture
def port():
    srv, p = server.spust_server(0)
    yield p
    srv.shutdown()


def test_odhad_jazyka_starych_funkci():
    assert odhad_jazyka("předseda vlády") == "cs"
    assert odhad_jazyka("Czech Prime Minister") == "en"
    assert odhad_jazyka("predseda vlády SR") == "sk"
    assert odhad_jazyka("miniszterelnök") == "hu"
    assert odhad_jazyka("starosta", "en") == "cs"           # české slovo pozná i u anglického fotografa
    assert odhad_jazyka("XYZ", "en") == "en"                 # nic nenapoví -> jazyk popisků


def test_osoba_txt_jazykove_verze_a_zpetna_kompatibilita():
    info = {"strana": "ANO", "popisy": {"cs": "předseda vlády", "en": "Czech Prime Minister"}, "jmena": {"hu": "Babiš Andrej"}}
    t = text_info(info)
    assert t.splitlines()[0] == "popis: předseda vlády"       # starší verze programu přečtou jen češtinu
    assert rozeber_info(t) == info
    assert "popis: \n" in text_info({"popisy": {"en": "Mayor"}})  # bez češtiny starší verze nedostanou angličtinu
    # starý formát: jazyk se odhadne
    assert rozeber_info("popis: Czech Prime Minister\nstrana: ANO\n")["popisy"] == {"en": "Czech Prime Minister"}


def test_slouceni_po_jazycich_nic_neprepise():
    moje = {"strana": "ANO", "popisy": {"cs": "premiér"}, "jmena": {}}
    cizi = {"strana": "ANO", "popisy": {"cs": "předseda vlády", "en": "Prime Minister"}, "jmena": {"hu": "Babiš Andrej"}}
    nove, rozdily = sluc_info(moje, cizi)
    assert nove["popisy"] == {"cs": "premiér", "en": "Prime Minister"} and nove["jmena"] == {"hu": "Babiš Andrej"}
    assert rozdily == [("popis (cs)", "premiér", "předseda vlády")]


def test_popisek_bere_funkci_v_jazyce_akce():
    d = osoba("Andrej Babiš", "Politici")
    S.uloz_osobu("Andrej Babiš", {"popis": "předseda vlády", "jazyk": "cs"}, cast=["popis"])
    S.uloz_osobu("Andrej Babiš", {"popis": "Czech Prime Minister", "jazyk": "en"}, cast=["popis"])
    assert cti_info(d)["popisy"] == {"cs": "předseda vlády", "en": "Czech Prime Minister"}   # čeština zůstala
    o = Databaze().osoba("Andrej Babiš")
    assert formatuj_jmeno("{popis} {jmeno}", o, o.jmeno, N.jazyk_funkci("ap")) == "Czech Prime Minister Andrej Babiš"
    assert formatuj_jmeno("{jmeno} ({popis})", o, o.jmeno, "cs") == "Andrej Babiš (předseda vlády)"
    # chybí slovenská funkce -> prázdná (nikdy čeština) a nahlásí se
    assert formatuj_jmeno("{jmeno} ({popis})", o, o.jmeno, "sk") == "Andrej Babiš"
    assert chybejici_funkce("{jmeno} ({popis})", [o], "sk") == ["Andrej Babiš"]
    assert chybejici_funkce("{jmeno}", [o], "sk") == []      # formát funkci nechce -> nic nechybí
    # jméno pro jazyk
    S.uloz_osobu("Andrej Babiš", {"jmena": {"hu": "Babiš Andrej"}}, cast=["jmena"])
    o = Databaze().osoba("Andrej Babiš")
    assert formatuj_jmeno("{jmeno}", o, o.jmeno, "hu") == "Babiš Andrej" and o.jmeno == "Andrej Babiš"


def test_hromadny_presun_spatneho_jazyka():
    d = osoba("Jan Novák", "Politici")
    (d / "osoba.txt").write_text("popis: primátor\nstrana: \n", encoding="utf-8")   # starý formát
    assert S.preved_stare_funkce("en") == 1
    assert cti_info(d)["popisy"] == {"cs": "primátor"}         # české slovo se pozná i u anglického fotografa
    S.presun_funkce(["Jan Novák"], "cs", "en")
    assert cti_info(d)["popisy"] == {"en": "primátor"}


def test_sdileni_cesky_a_anglicky_fotograf(tmp_path):
    # Lukáš (cs) má českou funkci, kolega (en) anglickou – po výměně má každý obě a nic se nesmíchá
    osoba("Andrej Babiš", "Politici", DATA / "obama.jpg")
    S.uloz_osobu("Andrej Babiš", {"popis": "předseda vlády", "jazyk": "cs"}, cast=["popis"])
    lukas, _p = export_databaze(skupiny=["Politici"], cil_slozka=tmp_path / "l")
    shutil.rmtree(N.TVARE)
    osoba("Andrej Babiš", "Politici", DATA / "obama.jpg")
    S.uloz_osobu("Andrej Babiš", {"popis": "Czech Prime Minister", "jazyk": "en"}, cast=["popis"])
    kolega, _p = export_databaze(skupiny=["Politici"], cil_slozka=tmp_path / "k")
    import_databaze(lukas, provest=True)
    assert cti_info(N.TVARE / "Politici" / "Andrej Babiš")["popisy"] == {"cs": "předseda vlády", "en": "Czech Prime Minister"}
    # export ze starší verze (jen „popis:“) s anglickým textem se jako čeština nezařadí
    shutil.rmtree(N.TVARE)
    osoba("Andrej Babiš", "Politici", DATA / "obama.jpg")
    stary = tmp_path / "stary.zip"
    with zipfile.ZipFile(kolega) as zi, zipfile.ZipFile(stary, "w") as zo:
        for n in zi.namelist():
            data = zi.read(n)
            if n.endswith("osoba.txt"):
                data = b"popis: Czech Prime Minister\nstrana: \n"
            zo.writestr(n, data)
    import_databaze(stary, provest=True)
    assert cti_info(N.TVARE / "Politici" / "Andrej Babiš")["popisy"] == {"en": "Czech Prime Minister"}


def test_jazyk_programu_a_popisku_zvlast(port):
    N.nastav_hodnotu("JAZYK_POPISKU_DOTAZ", "")
    st = _api(port, "/api/stav")
    assert st["jazyk_popisku"] == "cs" and not st["jazyk_popisku_dotaz"]
    d = osoba("Jan Novák", "Politici")
    (d / "osoba.txt").write_text("popis: Mayor of Ostrava\nstrana: \n", encoding="utf-8")
    _api(port, "/api/nastaveni", {"klic": "JAZYK_POPISKU", "hodnota": "en"})        # český program, anglické popisky
    st = _api(port, "/api/stav")
    assert st["jazyk"] == "cs" and st["jazyk_popisku"] == "en" and st["jazyk_popisku_dotaz"]
    assert "popis_en: Mayor of Ostrava" in (d / "osoba.txt").read_text(encoding="utf-8")   # převedeno jednou
    assert N.jazyk_funkci("") == "en" and N.jazyk_funkci("ap") == "en" and N.jazyk_funkci("cs") == "cs"
    # změna jazyka menu jazyk popisků nezmění
    _api(port, "/api/nastaveni", {"klic": "JAZYK", "hodnota": "hu"})
    assert _api(port, "/api/stav")["jazyk_popisku"] == "en"
    _api(port, "/api/nastaveni", {"klic": "JAZYK", "hodnota": "cs"})
    # úprava funkce přes API jde do jazyka popisků, čeština zůstane
    _api(port, "/api/sprava", {"op": "uloz_osobu", "puvodni": "Jan Novák",
                               "data": {"jmeno": "Jan Novák", "skupina": "Politici", "popis": "Mayor",
                                        "popisy": {"cs": "primátor"}}})
    assert cti_info(d)["popisy"] == {"en": "Mayor", "cs": "primátor"}
    with pytest.raises(urllib.error.HTTPError):
        _api(port, "/api/nastaveni", {"klic": "JAZYK_POPISKU", "hodnota": "de"})


def test_nova_akce_ma_vychozi_texty_v_jazyce_popisku(port):
    N.nastav_hodnotu("JAZYK_POPISKU", "en")
    from popisky.pm import vychozi_popisek
    v = vychozi_popisek()
    assert v["jazyk"] == "en" and "Pictured" in v["popisek"]
