"""Audit B3: odebraný správce, smazání u offline kolegy, výpadek sítě, varianty jmen."""
import shutil
import pytest
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S
from popisky.duplicity import najdi
from test_26_spravci_opravy import svet, _prepni, _sync, _lide  # noqa: F401
from test_73_sdileni_sdileni import _dva_spravci, _fotky


def test_oprava_odebraneho_spravce_u_offline_kolegy(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň")); _sync()
    _prepni("lukas", "eva"); _sync(); assert "Joe Biden" in _lide() and SP.seznam()["verze"] == 1
    _prepni("eva", "petr"); _sync()
    O.do_fronty("zadosti/Petr Novák.json", SP.zadost("Petr Novák")); _sync()
    _prepni("petr", "lukas"); _sync()
    z = Y.nacti_stav()["zadosti"]["Petr Novák"]
    O.do_fronty(SP.SOUBOR_REPO, SP.pridat("Petr Novák", z["klic"])); O.do_fronty("zadosti/Petr Novák.json", None); _sync()
    _prepni("lukas", "eva"); _sync(); assert SP.seznam()["verze"] == 2          # Eva zná Petra jako správce, pak offline
    _prepni("eva", "petr"); _sync(); assert SP.jsem_spravce()
    S.smaz_osoby(["Joe Biden"]); assert O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}) == "oprava"; _sync()
    _prepni("petr", "lukas"); _sync(); assert "Joe Biden" not in _lide()
    petr = next(s for s in SP.seznam()["spravci"] if not s.get("hlavni"))
    O.do_fronty(SP.SOUBOR_REPO, SP.odebrat(petr["klic"])); _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    eva = "Joe Biden" in _lide()
    print("Eva má Bidena:", eva, "seznam v", SP.seznam()["verze"], "neplatné:", Y.nacti_stav().get("opravy_neplatne"))
    assert not eva, "oprava podepsaná v době, kdy byl Petr správcem, se u offline kolegy zahodila → rozdílná databáze"


def test_smazani_osoby_a_offline_kolega_s_novou_fotkou(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    _sync()
    _prepni("lukas", "eva"); _sync()
    shutil.copy(DATA / "obama2.jpg", S._slozka_osoby("Joe Biden") / "nova_z_akce.jpg")   # Eva offline přidá fotku
    _prepni("eva", "lukas")
    S.smaz_osoby(["Joe Biden"]); O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}); _sync()
    _prepni("lukas", "eva"); hl = []
    Y.synchronizovat(hl.append, vynutit=True)
    print("Eva po připojení:", "Joe Biden" in _lide(), [h for h in hl if "Oprava" in h or "smaz" in h.lower()])
    kos = list((N.DATABAZE / "kos").rglob("nova_z_akce.jpg"))
    print("fotka v koši:", bool(kos))
    assert "Joe Biden" not in _lide()


def test_vypadek_site_pri_zapisu_nic_neztrati(svet, monkeypatch):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    _sync()
    S.smaz_osoby(["Andrej Babis"]); O.zaznamenej("smazat_osobu", {"jmeno": "Andrej Babis"})

    def vypadek(_g):
        raise Y.ChybaSynchronizace("GitHub není dostupný (timeout). Zkusím to později.")
    g.pred_patch = vypadek
    with pytest.raises(Y.ChybaSynchronizace):
        _sync()
    g.pred_patch = None
    assert Y.nacti_stav()["k_odeslani"], "fronta se po výpadku ztratila"
    _sync()
    assert any(k.startswith("opravy/") for k in g.soubory()) and not Y.nacti_stav().get("k_odeslani")


def test_varianty_jmena_dvou_kolegu_a_slouceni_vsem(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň")); _sync()
    _prepni("lukas", "eva"); osoba("Jan Novák", "Hokej", DATA / "obama.jpg"); _sync()
    _prepni("eva", "petr"); osoba("Novák Jan", "Hokej", DATA / "obama2.jpg"); osoba("Jan Novak", "Hokej", DATA / "obama_small.jpg"); _sync()
    _prepni("petr", "lukas"); _sync()
    pary = {frozenset((x["a"], x["b"])): x["duvod"] for x in najdi()}
    print(pary)
    assert pary.get(frozenset(("Jan Novák", "Novák Jan"))) == "stejne"
    for z in ("Novák Jan", "Jan Novak"):
        S.slouc_osoby(z, "Jan Novák"); O.zaznamenej("sloucit", {"z": z, "do": "Jan Novák"})
    _sync()
    for a, b in (("lukas", "eva"), ("eva", "petr")):
        _prepni(a, b); _sync(); _sync()
        nov = sorted(j for j in _lide() if "Nov" in j)
        assert nov == ["Jan Novák"], (b, nov)


def test_novy_kolega_po_zmene_seznamu_spravcu(svet):
    """Repo drží jen poslední spravci.json; podepsal ho správce (ne hlavní klíč). Přijme ho nový kolega?"""
    g = svet
    _dva_spravci(g)                       # v2 podepsal Lukášův klíč správce (ne hlavní .pem)
    _prepni("lukas", "petr")
    S.smaz_osoby(["Andrej Babis"]); O.zaznamenej("smazat_osobu", {"jmeno": "Andrej Babis"}); _sync()
    _prepni("petr", "eva")                # Eva se připojí poprvé až teď
    _sync(); _sync()
    sez = SP.seznam()
    st = Y.nacti_stav()
    print("Eva seznam:", sez.get("verze"), [s["jmeno"] for s in sez["spravci"]],
          "opravy:", len(st.get("opravy", {})), "neplatné:", len(st.get("opravy_neplatne", [])), "lidé:", sorted(_lide()))
    assert sez.get("verze", 0) >= 2, "nový kolega nepřijal seznam správců (podepsaný správcem, ne hlavním klíčem)"
    assert "Andrej Babis" not in _lide()
