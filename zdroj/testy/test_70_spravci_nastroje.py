"""Nástroje správce sdílené databáze (B6): řetěz důvěry správců, Doktor, stav kolegů, příkazy na dálku,
vyčištění naučených tváří, přepodepsání seznamu hlavním klíčem, minimální verze programu."""
import json
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, doktor as DK
from test_26_spravci_opravy import svet, _sync, _prepni, _lide  # noqa: F401
from test_73_sdileni_sdileni import _dva_spravci


def _hlavni(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))


def test_certifikaty_retez_k_hlavnimu_klici(svet):
    g = svet
    _dva_spravci(g)
    sez = SP.seznam()
    assert sez["verze"] == 2 and sez["klic"] != SP.hlavni_verejny()            # v2 podepsal správce
    assert all(SP._cert_plati(s) for s in sez["spravci"])
    assert SP.nelze_overit(sez) == []
    # nový kolega (bez místního seznamu) ho přijme jen díky certifikátům
    _prepni("lukas", "eva"); _sync()
    assert SP.seznam()["verze"] == 2


def test_offline_kolega_preskoci_verze_seznamu(svet):
    """Eva zná v1 (jen Lukáš); mezitím Lukáš přidal Petra (v2) a Petr přidal Karla (v3, podepsal Petr)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    g = svet
    _hlavni(g); _sync()
    _prepni("lukas", "eva"); _sync(); assert SP.seznam()["verze"] == 1
    _prepni("eva", "lukas")
    _dva_spravci_bez_hlavniho = None  # noqa: F841
    _prepni("lukas", "petr"); _sync()
    O.do_fronty("zadosti/Petr Novák.json", SP.zadost("Petr Novák")); _sync()
    _prepni("petr", "lukas"); _sync()
    O.do_fronty(SP.SOUBOR_REPO, SP.pridat("Petr Novák", Y.nacti_stav()["zadosti"]["Petr Novák"]["klic"])); _sync()
    _prepni("lukas", "petr"); _sync(); assert SP.jsem_spravce()
    karel = SP._b64(Ed25519PrivateKey.generate().public_key().public_bytes(
        __import__("cryptography.hazmat.primitives.serialization", fromlist=["x"]).Encoding.Raw,
        __import__("cryptography.hazmat.primitives.serialization", fromlist=["x"]).PublicFormat.Raw))
    O.do_fronty(SP.SOUBOR_REPO, SP.pridat("Karel", karel)); _sync()
    assert SP.seznam()["verze"] == 3
    _prepni("petr", "eva"); _sync()
    assert SP.seznam()["verze"] == 3, "kolega, který přeskočil verzi seznamu, ho musí přijmout (řetěz certifikátů)"


def test_odebrany_spravce_se_sam_nevrati(svet):
    """Odebraný správce (má platný certifikát) podepíše novější seznam, kde se vrátí – kolega ho nepřijme."""
    g = svet
    _dva_spravci(g)
    petr = next(s for s in SP.seznam()["spravci"] if not s.get("hlavni"))
    O.do_fronty(SP.SOUBOR_REPO, SP.odebrat(petr["klic"])); _sync()
    v3 = SP.seznam()
    assert v3["verze"] == 3 and any(b["klic"] == petr["klic"] for b in v3["byvali"])
    _prepni("lukas", "eva"); _sync(); assert SP.seznam()["verze"] == 3
    # Petr (u sebe ještě v2) podepíše v4 se sebou
    _prepni("eva", "petr")
    podvrh = SP.podepis({"verze": 4, "spravci": v3["spravci"] + [dict(petr)], "byvali": []})
    _prepni("petr", "eva")
    assert not SP.prijmi(podvrh)


def test_stary_seznam_bez_certifikatu_a_prepodepsani(svet):
    """Seznam ze starší verze (bez certifikátů, podepsaný správcem) nový kolega neověří → Doktor to ukáže
    a hlavní správce ho přepodepíše hlavním klíčem."""
    g = svet
    _dva_spravci(g)
    # simulace starého formátu: záznamy bez certifikátu, podepsáno Lukášovým klíčem
    sez = SP.seznam()
    stary = SP.podepis({"verze": 3, "spravci": [{k: v for k, v in s.items() if k not in ("pridal", "cert", "pridan")}
                                                 for s in sez["spravci"]], "kdy": "x"})
    SP.LOKALNI.write_text(json.dumps(stary), encoding="utf-8")
    O.do_fronty(SP.SOUBOR_REPO, stary); _sync()
    assert SP.nelze_overit() != []
    texty = [n["text"] for n in DK.kontrola()["nalezy"]]
    assert any("neověří" in t for t in texty)
    _prepni("lukas", "eva"); _sync()
    assert SP.seznam()["verze"] == 0                         # nový kolega starý seznam neověří
    _prepni("eva", "lukas")
    O.do_fronty(SP.SOUBOR_REPO, SP.prepodepsat(g.pem, min_verze="1.0")); _sync()
    assert SP.nelze_overit() == [] and SP.seznam()["min_verze"] == "1.0"
    _prepni("lukas", "eva"); _sync()
    assert SP.seznam()["verze"] == 4


def test_doktor_najde_a_napravi_prepsanou_opravu(svet):
    g = svet
    _hlavni(g); _sync()
    S.smaz_osoby(["Joe Biden"]); O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}); _sync()
    cesta = next(k for k in g.soubory() if k.startswith("opravy/"))
    soubory = dict(g.soubory()); soubory[cesta] = g._blob(b'{"id":"x"}'); g.hlava = g._commit(g._strom(soubory), [])
    soubory = dict(g.soubory()); soubory["opravy/20990101T000000-deadbeef.json"] = g._blob(b'{"id":"deadbeef"}')
    g.hlava = g._commit(g._strom(soubory), [])
    n = DK.kontrola()["nalezy"]
    prepsana = next(x for x in n if x["napravit"] == "obnovit_opravu")
    smazat = next(x for x in n if x["napravit"] == "smazat_soubor" and "deadbeef" in x["data"]["cesta"])
    DK.napravit(prepsana["napravit"], prepsana["data"])
    DK.napravit(smazat["napravit"], smazat["data"])
    _sync()
    assert json.loads(g.bloby[g.soubory()[cesta]]).get("podpis")
    assert "opravy/20990101T000000-deadbeef.json" not in g.soubory()
    assert not any(x["napravit"] in ("obnovit_opravu", "smazat_soubor") for x in DK.kontrola()["nalezy"])


def test_doktor_duplicity_napric_balicky_a_slouceni(svet):
    g = svet
    _hlavni(g); _sync()
    _prepni("lukas", "eva"); osoba("Andrej Babiš", "Politici", DATA / "obama2.jpg"); _sync()
    _prepni("eva", "lukas"); _sync()
    n = DK.kontrola()["nalezy"]
    x = next(x for x in n if x["napravit"] == "sloucit")
    assert {x["data"]["z"], x["data"]["do"]} == {"Andrej Babis", "Andrej Babiš"}
    DK.napravit("sloucit", x["data"]); _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert len([j for j in _lide() if "Babi" in j]) == 1


def test_stav_kolegu_a_prikazy(svet):
    g = svet
    _hlavni(g); _sync()
    _prepni("lukas", "eva"); _sync()
    assert any(k.startswith("stav/") for k in g.soubory())
    _prepni("eva", "lukas"); _sync()
    kol = {k["jmeno"]: k for k in DK.stav_kolegu()}
    assert "Eva Malá" in kol and kol["Eva Malá"]["seznam_verze"] == 1
    # příkaz jen pro Evu: znovu provést opravy
    DK.vytvor_prikaz("znovu_opravy", "Eva Malá"); DK.vytvor_prikaz("konvergence", "*"); _sync()
    _prepni("lukas", "eva"); _sync()
    hot = Y.nacti_stav()["prikazy_hotove"]
    assert {h["typ"] for h in hot.values()} == {"znovu_opravy", "konvergence"}
    _sync()                                                   # podruhé se nic neprovede
    assert len(Y.nacti_stav()["prikazy_hotove"]) == 2
    _prepni("eva", "petr"); _sync()
    assert {h["typ"] for h in Y.nacti_stav().get("prikazy_hotove", {}).values()} == {"konvergence"}
    # podvržený příkaz (nepodepsaný) se neprovede
    soubory = dict(g.soubory())
    soubory["prikazy/abcdef0123456789.json"] = g._blob(json.dumps({"id": "abcdef0123456789", "typ": "resync", "cil": "*",
                                                                   "do": "2099-01-01T00:00:00"}).encode())
    g.hlava = g._commit(g._strom(soubory), [])
    _sync()
    assert "abcdef0123456789" not in Y.nacti_stav().get("prikazy_hotove", {})
    with pytest.raises(SP.ChybaSpravcu):
        DK.vytvor_prikaz("resync")                            # Petr není správce


def test_vycistit_naucene_u_vsech(svet):
    from test_73_sdileni_naucene import _nauc, _vyrez, _stav_naucenych
    g = svet
    _hlavni(g); _sync()
    _prepni("lukas", "eva"); _sync()
    _nauc("Joe Biden", _vyrez("obama.jpg"), _vyrez("biden.jpg")); _sync()
    _prepni("eva", "lukas"); _sync()
    assert _stav_naucenych("Joe Biden") == (2, 2)
    DK.vycistit_naucene("Joe Biden"); _sync()
    assert _stav_naucenych("Joe Biden") == (0, 0)
    _prepni("lukas", "eva"); _sync(); _sync()
    assert _stav_naucenych("Joe Biden") == (0, 0), "u Evy (autorky) se naučené tváře musí smazat a nevrátit"
    _prepni("eva", "petr"); _sync(); _sync()
    assert _stav_naucenych("Joe Biden") == (0, 0)
    h = next(x for x in O.prehled()["historie"] if x["typ"] == "vycistit_naucene")
    assert h["nevratna"]


def test_min_verze_a_upozorneni(svet):
    g = svet
    _hlavni(g); _sync()
    O.do_fronty(SP.SOUBOR_REPO, SP.nastav_min_verze("999.0")); _sync()
    _prepni("lukas", "eva"); _sync()
    p = O.prehled()
    assert p["min_verze"] == "999.0" and p["verze_programu"]
    with pytest.raises(SP.ChybaSpravcu):
        SP.nastav_min_verze("1.0")                            # Eva není správce


def test_upravy_udaju_ze_serveru(svet):
    """Úprava funkce / strany / skupiny v Databázi (server /api/sprava) se rozešle jako oprava „upravit“."""
    from popisky import server
    g = svet
    _hlavni(g); _sync()
    srv, port = server.spust_server(0)
    try:
        import http.client
        from conftest import hlavicky_aplikace
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        c.request("POST", "/api/sprava", body=json.dumps({"op": "uloz_osobu", "puvodni": "Joe Biden",
                                                           "data": {"jmeno": "Joe Biden", "skupina": "Politici",
                                                                    "strana": "Demokraté", "popis": "prezident USA",
                                                                    "jazyk": "cs"}}),
                  headers={"Host": f"127.0.0.1:{port}", **hlavicky_aplikace()})
        odp = json.loads(c.getresponse().read())
    finally:
        srv.shutdown()
    assert odp.get("sdileni") == "oprava", odp
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    from popisky.databaze import cti_info
    i = cti_info(S._slozka_osoby("Joe Biden"))
    assert i["strana"] == "Demokraté" and i["popisy"].get("cs") == "prezident USA"


def test_ztraceny_navrh_se_posle_znovu_a_zamitnuty_zapomene(svet):
    g = svet
    _hlavni(g); _sync()
    _prepni("lukas", "petr"); _sync()
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"}) == "navrh"
    _sync()
    s = {k: v for k, v in g.soubory().items() if not k.startswith("navrhy/")}
    g.hlava = g._commit(g._strom(s), [])
    _sync()
    assert any(k.startswith("navrhy/") for k in g.soubory()), "ztracený návrh se poslal znovu"
    _prepni("petr", "lukas"); _sync()
    nid = next(iter(Y.nacti_stav()["navrhy"]))
    O.zamitni_navrh(nid); _sync()
    assert f"vyrizene/{nid}.json" in g.soubory()
    _prepni("lukas", "petr"); _sync(); _sync()
    assert Y.nacti_stav().get("moje_navrhy") == {}
    assert not any(k.startswith("navrhy/") for k in g.soubory()), "zamítnutý návrh se už neposílá"
