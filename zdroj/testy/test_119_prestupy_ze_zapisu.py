"""Přestupy poznané ze Soupisky ze zápisu: hráč v zápisu za jiný klub, než ve kterém je v databázi, se po nahrání
nabídne k potvrzení. Sám se nepřesune nikdo; co bývá omyl, je předem odškrtnuté."""
import json
import time
import urllib.request

import pytest
from conftest import N, DATA, hlavicky_aplikace, osoba
from popisky import pm, prestupy as PR, prestupy_zapis as PZ, server, sporty as SPT, sprava as S, zapis as ZA
from popisky.databaze import Databaze
from popisky.kody import import_kodu, nacti

DNES = time.strftime("%d.%m.%Y")


def _soupiska(klub, text, zkratka=""):
    (N.SOUPISKY / f"{klub}.csv").write_text("cislo;jmeno;post\n" + text, encoding="utf-8")
    if zkratka:
        z = pm.nacti_zkratky(); z[klub] = zkratka; pm.uloz_zkratky(z)


def _tym(klub, pred, *lide):
    return {"klub": klub, "predpona": pred, "pripona": "", "lide": [
        {"kod": f"{pred}{c}" if c else f"{pred}T", "cislo": c, "jmeno": j, "post": "" if c else "trenér"} for c, j in lide]}


def _navrh(*tymy, datum=DNES, sport=""):
    return PZ.navrh(list(tymy), datum, sport)


def _uloz(*tymy, ano=None, datum=DNES, cil=None):
    """Uloží soupisku do databáze; ano = zaškrtnutá jména (None = co je zaškrtnuté předem)."""
    r = _navrh(*tymy, datum=datum)
    return ZA.uloz_soupisku({"tymy": list(tymy), "nahrat": True, "info": {"datum": datum}, "prestupy": [
        x["id"] for x in r if (x["zaskrtnuto"] if ano is None else x["jmeno"] in ano)]}, cil)


def _kluby(jmeno):
    return {k: c for k, (c, _j) in PZ._clenstvi().get(jmeno.casefold(), {}).items()}


def _zaklad():
    _soupiska("HC Domácí", "49;Jan Novák;útočník\n12;Petr Starý;\n", "V")
    _soupiska("HC Hosté", "7;Karel Rychlý;\n", "H")


def test_pozna_provede_a_vrati():
    _zaklad()
    tym = _tym("HC Hosté", "H", ("9", "Jan Novak"), ("7", "Karel Rychlý"), ("20", "Nový Hráč"))
    r = _navrh(tym)
    assert r == [{"id": "jannovak|hchoste", "jmeno": "Jan Novák", "z": [{"klub": "HC Domácí", "cislo": "49"}], "do": "HC Hosté",
                  "cislo": "9", "zaskrtnuto": True, "duvod": "", "radek": [0, 0]}]
    assert _kluby("Jan Novák") == {"HC Domácí": "49"}                       # návrh nic nemění
    v = _uloz(tym)["prestupy"]
    assert v["hotovo"] == ["Jan Novák"] and v["nechano"] == [] and _kluby("Jan Novák") == {"HC Hosté": "9"}
    o = Databaze().osoba("Jan Novák")
    assert (o.klub, o.cislo, o.kod) == ("HC Hosté", "9", "H9")
    assert _navrh(tym) == [] and "prestupy" not in _uloz(tym)
    assert PZ.vrat(v["vratit"]) == ["Jan Novák"]
    assert _kluby("Jan Novák") == {"HC Domácí": "49"}
    assert ("49", "Jan Novák", "útočník") in S._cti_soupisku("HC Domácí")
    o = Databaze().osoba("Jan Novák")
    assert (o.klub, o.cislo, o.kod) == ("HC Domácí", "49", "V49")
    with pytest.raises(ValueError):
        PZ.vrat(v["vratit"])


def test_nezaskrtnuty_zustane_jak_byl_a_je_jen_v_souboru_pro_pm(tmp_path):
    _zaklad()
    tym = _tym("HC Hosté", "H", ("9", "Jan Novák"), ("12", "Petr Starý"), ("20", "Nový Hráč"))
    r = _uloz(tym, ano=["Petr Starý"], cil=tmp_path / "kody.txt")
    assert r["prestupy"]["hotovo"] == ["Petr Starý"] and r["prestupy"]["nechano"] == ["Jan Novák"]
    assert _kluby("Jan Novák") == {"HC Domácí": "49"} and _kluby("Petr Starý") == {"HC Hosté": "12"}
    assert _kluby("Nový Hráč") == {"HC Hosté": "20"}
    from pathlib import Path
    pm_txt = Path(r["soubor"]).read_text(encoding="utf-8")
    assert "H9\tJan Novák" in pm_txt and "H12\tPetr Starý" in pm_txt
    x, = _navrh(tym)                                                        # příště předem nezaškrtnutý…
    assert (x["jmeno"], x["duvod"], x["zaskrtnuto"]) == ("Jan Novák", "minule", False)
    assert _navrh(_tym("HC Třetí", "T", ("5", "Jan Novák")))[0]["zaskrtnuto"]        # …ale jen u stejného klubu
    _uloz(tym, ano=["Jan Novák"])                                           # zaškrtnutím přestoupí a zapomene se to
    assert _kluby("Jan Novák") == {"HC Hosté": "9"} and PZ._nacti_nechat() == {}


def test_bez_rozhodnuti_se_nikdo_nepresune():
    _zaklad()
    for ids in ({}, {"prestupy": None}, {"prestupy": ["cizí|id", 5, None]}, {"prestupy": "jannovak|hchoste"}):
        r = ZA.uloz_soupisku({"tymy": [_tym("HC Hosté", "H", ("9", "Jan Novák"))], "nahrat": True, **ids})
        assert r["prestupy"]["hotovo"] == [] and _kluby("Jan Novák") == {"HC Domácí": "49"}


def test_kdo_uz_je_v_obou_klubech_se_da_srovnat():
    """Starší verze hráče ze zápisu přidaly do nového klubu a ve starém nechaly."""
    _zaklad(); S._pridej_na_soupisku("HC Hosté", "9", "Jan Novák")
    tym = _tym("HC Hosté", "H", ("9", "Jan Novák"))
    _uloz(tym, ano=[]); assert _kluby("Jan Novák") == {"HC Domácí": "49", "HC Hosté": "9"}
    _uloz(tym, ano=["Jan Novák"]); assert _kluby("Jan Novák") == {"HC Hosté": "9"}


def test_trener_prestoupi_a_vrati_se_s_kodem():
    import_kodu("VT\ttrenér Adam Kouč z Domácích\tHC Domácí\nV1\tJan První z Domácích\tHC Domácí", "k.txt")
    pred = next(o for o in nacti()["HC Domácí"]["osoby"] if o["jmeno"] == "Adam Kouč")
    tym = _tym("HC Hosté", "H", ("", "Adam Kouč"), ("3", "Jiný Hráč"))
    assert [(x["jmeno"], x["cislo"], x["duvod"]) for x in _navrh(tym)] == [("Adam Kouč", "", "")]
    v = _uloz(tym)["prestupy"]
    assert set(_kluby("Adam Kouč")) == {"HC Hosté"} and Databaze().osoba("Adam Kouč").kod == "HT"
    PZ.vrat(v["vratit"])
    assert set(_kluby("Adam Kouč")) == {"HC Domácí"}
    zpet = next(o for o in nacti()["HC Domácí"]["osoby"] if o["jmeno"] == "Adam Kouč")
    assert (zpet["kod"], zpet["post"], zpet["pm"]) == (pred["kod"], pred["post"], pred["pm"])


def test_reprezentace_se_nenabizi():
    _zaklad()
    repre, tym = _tym("Česko U20", "C", ("9", "Jan Novák")), _tym("HC Hosté", "H", ("9", "Jan Novák"))
    assert _navrh(repre) == []
    _uloz(repre)
    assert [z["klub"] for z in _navrh(tym)[0]["z"]] == ["HC Domácí"]
    _uloz(tym)
    assert set(_kluby("Jan Novák")) == {"Česko U20", "HC Hosté"}            # z reprezentace nevypadne
    for k, ano in (("Slovensko", 1), ("Reprezentace ČR", 1), ("Czech Republic", 1), ("ČR do 19 let", 1),
                   ("HC Slovan", 0), ("FC Slovensko město", 0), ("HC Domácí", 0)):
        assert PZ.je_reprezentace(k) == bool(ano), k


def test_duvody_k_odskrtnuti():
    duvod = lambda r: {x["jmeno"]: x["duvod"] for x in r}
    _zaklad()
    _soupiska("FC Kopaná", "4;Petr Starý;\n")
    _soupiska("HC Domácí B", "55;Béčko Hráč;\n")
    _soupiska("HC Čtvrtí", "30;Jakub Lev;\n")
    _soupiska("HC Pátí", "31;Jakub Lev (Pátí);\n")
    for k, s in (("HC Domácí", "Hokej"), ("FC Kopaná", "Fotbal")):
        S.nastav_sport_klubu(k, s)
    assert duvod(_navrh(_tym("FC Kopaná", "K", ("9", "Jan Novák")))) == {}      # jiný sport se nenabízí, viz test_126
    S.nastav_sport_klubu("FC Kopaná", "Liga")                                   # vlastní skupina, sport z ní nejde poznat
    assert duvod(_navrh(_tym("FC Kopaná", "K", ("9", "Jan Novák")))) == {"Jan Novák": "sport"}
    assert duvod(_navrh(_tym("HC Domácí", "V", ("55", "Béčko Hráč")))) == {"Béčko Hráč": "rezerva"}
    assert duvod(_navrh(_tym("HC Hosté", "H", ("30", "Jakub Lev")))) == {"Jakub Lev": "jmenovec"}
    assert duvod(_navrh(_tym("HC Hosté", "H", ("40", "Béčko Hráč")), datum="1.2.2020")) == {"Béčko Hráč": "stary"}


def test_stejne_jmeno_v_obou_tymech_neni_prestup():
    _zaklad()
    assert _navrh(_tym("HC Domácí", "V", ("49", "Jan Novák")), _tym("HC Hosté", "H", ("9", "Jan Novák"))) == []


def test_prohozene_tymy_predem_odskrtnute():
    _soupiska("HC Domácí", "".join(f"{i};Hráč Číslo{'abcdefgh'[i - 1]};\n" for i in range(1, 9)))
    _soupiska("HC Hosté", "77;Karel Rychlý;\n")
    r = _navrh(_tym("HC Hosté", "H", *[(str(i), f"Hráč Číslo{'abcdefgh'[i - 1]}") for i in range(1, 9)]))
    assert len(r) == 8 and {x["duvod"] for x in r} == {"hromadne"} and not any(x["zaskrtnuto"] for x in r)


def test_vraci_se_do_byvaleho_klubu(monkeypatch):
    """Kdo z klubu dřív přestoupil, toho import nevrátí; zápis po přestupu nabídne návrat, starší zápis ne."""
    _zaklad()
    _soupiska("HC Domácí", "12;Petr Starý;\n"); _soupiska("HC Hosté", "9;Jan Novák;\n")
    monkeypatch.setattr(PR, "platne", lambda: {"jan novák": {"id": "a" * 16, "jmeno": "Jan Novák", "z": "HC Domácí",
                                               "do": "HC Hosté", "kdy": time.strftime("%Y-%m-%dT00:00:01", time.localtime(time.time() - 5 * 86400))}})
    pred_10 = time.strftime("%d.%m.%Y", time.localtime(time.time() - 10 * 86400))
    for datum, duvod in ((pred_10, "novejsi"), ("", "novejsi"), (DNES, "")):
        r = _navrh(_tym("HC Domácí", "V", ("48", "Jan Novák")), datum=datum)
        assert [(x["duvod"], x["cislo"]) for x in r] == [(duvod, "48")], datum
        assert set(_kluby("Jan Novák")) == {"HC Hosté"}
    r = _uloz(_tym("HC Domácí", "V", ("48", "Jan Novák")))
    assert _kluby("Jan Novák") == {"HC Domácí": "48"} and r["import"][0]["prestoupili"] == []


def test_sport_a_skupina_jdou_s_hracem_a_zpet():
    _zaklad(); _soupiska("FC Kopaná", "4;Někdo Jiný;\n")
    S.nastav_sport_klubu("HC Domácí", "Futsal"); S.nastav_sport_klubu("FC Kopaná", "Fotbal")
    osoba("Jan Novák", "Futsal", DATA / "obama.jpg")
    v = _uloz(_tym("FC Kopaná", "K", ("9", "Jan Novák")), ano=["Jan Novák"])["prestupy"]
    assert Databaze().osoba("Jan Novák").skupina == "Fotbal"
    PZ.vrat(v["vratit"])
    assert Databaze().osoba("Jan Novák").skupina == "Futsal"


def test_kolegum_jde_bezny_prestup():
    """Záznam přestupu je stejný jako z dialogu Přestup…, takže ho umí i starší verze u kolegů."""
    _zaklad()
    N.nastav_hodnotu("SDILENI_REPO", "nekdo/databaze"); N.nastav_hodnotu("SDILENI_JMENO", "LK")
    from popisky import synchronizace as SY
    SY._uloz_stav({})
    puvodni = SY.nastaveno
    SY.nastaveno = lambda *a, **k: True
    try:
        v = _uloz(_tym("HC Hosté", "H", ("9", "Jan Novák")))["prestupy"]
        d = PR.platne()["jan novák"]
        assert (d["z"], d["do"], d["cislo"]) == ("HC Domácí", "HC Hosté", "9") and PR.platny(d)
        assert PR.proved_vse() == 0 and _kluby("Jan Novák") == {"HC Hosté": "9"}
        PZ.vrat(v["vratit"])
        d = PR.platne()["jan novák"]
        assert (d["z"], d["do"], d["cislo"]) == ("HC Hosté", "HC Domácí", "49")
        assert PR.proved_vse() == 0 and _kluby("Jan Novák") == {"HC Domácí": "49"}
    finally:
        SY.nastaveno = puvodni
        SY._uloz_stav({})


def test_api_odolne_vuci_nesmyslum():
    _zaklad()
    srv, port = server.spust_server(0)
    try:
        def api(cesta, d, hlavicky=None):
            q = urllib.request.Request(f"http://127.0.0.1:{port}{cesta}", json.dumps(d).encode(), hlavicky or hlavicky_aplikace())
            try:
                return json.loads(urllib.request.urlopen(q).read())
            except urllib.error.HTTPError as e:
                return {"kod": e.code, **json.loads(e.read() or b"{}")}
        for tymy in (None, "x", [1], [{}], [{"klub": "HC Hosté"}], [{"klub": "HC Hosté", "lide": "x"}], [{"klub": "../../x", "lide": [None, {"kod": "H1"}]}],
                     [{"klub": "HC Hosté", "lide": [{"kod": "H9", "jmeno": 5}]}]):
            assert api("/api/zapis/prestupy", {"tymy": tymy, "info": "x", "sport": 3}) == {"prestupy": []}, tymy
        assert api("/api/zapis/prestupy", {"tymy": []}, {"Content-Type": "application/json"})["kod"] == 403    # cizí stránka
        assert "chyba" in api("/api/sprava", {"op": "prestupy_zapisu_vratit", "vratit": "neznámá"})
        assert "chyba" in api("/api/zapis/uloz", {"tymy": "x", "nahrat": True})
        assert _kluby("Jan Novák") == {"HC Domácí": "49"}
    finally:
        srv.shutdown()


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_prehled_nad_tabulkou(prohlizec):
    from playwright.sync_api import sync_playwright
    _zaklad()
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    _soupiska("HC Domácí", "49;Jan Novák;\n12;Petr Starý;\n3;Ota Třetí;\n", "V")
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as p:
            b = getattr(p, prohlizec).launch(); pg = b.new_page(viewport={"width": 1300, "height": 900})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click('nav a[data-p="zapis"]')

            def otevri(lide):
                pg.evaluate("""async lide=>{if(!DB)await nactiDb(); ZP={tymy:[{tym:"A",nazev:"HC Hosté",klub:"HC Hosté",predpona:"H",pripona:"",lide}],
                    info:{},kluby:[],zkratky:{},hid:""}; zpKresli()}""",
                            [{"cislo": c, "suf": c, "jmeno": j, "post": "", "zahrnout": True} for c, j in lide])
            otevri([("9", "Jan Novák"), ("12", "Petr Starý"), ("30", "Ota Třetí"), ("7", "Karel Rychlý")])
            pg.wait_for_selector("#zpPrestupy .zpr-i")
            karta = pg.inner_text("#zpPrestupy")
            assert "HC Domácí → HC Hosté" in karta and "č. 49 → č. 9" in karta and "Karel Rychlý" not in karta, karta
            assert "Přestoupí 3 z 3" in karta
            pg.click("#zprVse"); assert "Přestoupí 0 z 3" in pg.inner_text("#zpPrestupy")
            pg.click("#zprVse"); pg.click('#zpPrestupy label[for="zprI1"]')                   # Petra ne
            assert "Přestoupí 2 z 3" in pg.inner_text("#zpPrestupy")
            pg.fill('#zpTymy input[data-oi="0"][data-k="cislo"]', "19")                       # úprava tabulky volbu zachová
            pg.wait_for_function("()=>document.querySelector('#zpPrestupy').innerText.includes('č. 19')")
            assert "Přestoupí 2 z 3" in pg.inner_text("#zpPrestupy") and not pg.is_checked("#zprI1")
            assert _kluby("Jan Novák") == {"HC Domácí": "49"}
            pg.evaluate("()=>{zpUloz(true)}"); pg.wait_for_selector("#dlg ul.zp-souhrn")
            souhrn = pg.inner_text("#dlg")
            assert "Přestoupilo: 2" in souhrn and "Zůstali v původním klubu: Petr Starý" in souhrn, souhrn
            assert _kluby("Jan Novák") == {"HC Hosté": "19"} and _kluby("Petr Starý") == {"HC Domácí": "12"}
            pg.click("#dlg .btn.pri"); pg.wait_for_selector("#toast.akce")
            assert not pg.is_visible("#zpPrestupy")
            pg.click("#toast button"); pg.wait_for_function("()=>document.querySelector('#toast').textContent.includes('vrácený')")
            assert _kluby("Jan Novák") == {"HC Domácí": "49"} and _kluby("Ota Třetí") == {"HC Domácí": "3"}
            # jméno opravené těsně před uložením: nový přestup se napřed ukáže, neprovede se potichu
            otevri([("7", "Karel Rychlý"), ("9", "Jan Nov")])
            pg.wait_for_timeout(900); assert not pg.is_visible("#zpPrestupy")
            pg.evaluate("""()=>{const i=document.querySelector('#zpTymy input[data-oi="1"][data-k="jmeno"]'); i.value="Jan Novák"; i.dispatchEvent(new Event("input")); zpUloz(true)}""")
            pg.wait_for_selector("#zpPrestupy .zpr-i"); pg.wait_for_timeout(500)
            assert not pg.is_visible("#dlg ul.zp-souhrn") and _kluby("Jan Novák") == {"HC Domácí": "49"}
            assert not chyby, chyby
            b.close()
    finally:
        srv.shutdown()


def test_synchronizace_hrace_z_reprezentace_nevyradi():
    """Dřív přestup při synchronizaci (i ruční) odebral hráče ze všech ostatních soupisek, tedy i z reprezentace."""
    _soupiska("HC Domácí", "49;Jan Novák;\n"); _soupiska("HC Hosté", "7;Karel Rychlý;\n"); _soupiska("Česko", "18;Jan Novák;\n")
    d = {"id": "b" * 16, "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "cislo": "9", "sport": "", "kdy": time.strftime("%Y-%m-%dT%H:%M:%S")}
    assert PR.proved(d) and _kluby("Jan Novák") == {"HC Hosté": "9", "Česko": "18"}
    assert not PR.proved(d)
    PR.presun("Jan Novák", "HC Domácí", "49", z="HC Hosté")
    assert _kluby("Jan Novák") == {"HC Domácí": "49", "Česko": "18"}
    PR.presun("Jan Novák", "HC Hosté", "9", z="Česko")                      # výslovně z reprezentace
    assert _kluby("Jan Novák") == {"HC Hosté": "9"}


from test_88_audit_oprav import svet, Api  # noqa: F401,E402  (přípravek tří fotografů s falešným GitHubem)


def test_dorazi_ke_kolegum_i_s_vracenim(svet):
    from test_26_spravci_opravy import _prepni, _sync
    from test_zz_audit_d_prestupy_sdileni import _dalsi_sekunda, _o, _zaklad as _svet_zaklad
    api = Api()
    try:
        _svet_zaklad(svet)
        t = {"tymy": [_tym("HC Hoste", "H", ("9", "Jan Novak"))], "nahrat": True, "info": {"datum": DNES}}
        n = api("/api/zapis/prestupy", t)["prestupy"]
        assert [(x["jmeno"], x["zaskrtnuto"]) for x in n] == [("Jan Novak", True)]
        v = api("/api/zapis/uloz", dict(t, prestupy=[n[0]["id"]]))["prestupy"]
        assert v["hotovo"] == ["Jan Novak"] and _o("Jan Novak") == ("HC Hoste", "9", "H9")
        _dalsi_sekunda(); _sync(); _prepni("lukas", "eva"); _sync()
        assert _o("Jan Novak") == ("HC Hoste", "9", "H9") and set(_kluby("Jan Novak")) == {"HC Hoste"}
        _sync(); _prepni("eva", "lukas"); _sync()
        assert set(_kluby("Jan Novak")) == {"HC Hoste"}                          # od kolegy se do starého klubu nevrátí
        assert api("/api/sprava", {"op": "prestupy_zapisu_vratit", "vratit": v["vratit"]})["hotovo"] == ["Jan Novak"]
        _dalsi_sekunda(); _sync(); _prepni("lukas", "eva"); _sync()
        assert set(_kluby("Jan Novak")) == {"HC Test"} and _o("Jan Novak")[1] == "10"
    finally:
        api.stop()
