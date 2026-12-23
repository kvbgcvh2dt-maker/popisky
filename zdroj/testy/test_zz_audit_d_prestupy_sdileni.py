"""Audit D (23. 12. 2026): přestupy hráčů se sdílením mezi kolegy (Lukáš = hlavní správce, Eva, Petr).
Ověřuje, že přestup (i s přejmenováním, změnou čísla, návratem) dorazí ke kolegům, nevrátí se a že kódy PM / CR
soubory sedí u všech. Testy označené CHYBA na 2.8.3 selhávají."""
import time
from conftest import N, DATA, osoba
from popisky import spravci as SP, opravy as O, sprava as S, pm, prestupy as PR
from popisky.databaze import Databaze
from test_88_audit_oprav import svet, Api  # noqa: F401  (přípravek tří fotografů s falešným GitHubem)
from test_26_spravci_opravy import _prepni, _sync


def _o(jmeno):
    o = Databaze().osoby.get(N.normalizuj(jmeno))
    return (o.klub, str(o.cislo or ""), o.kod) if o else None


def _cr(klub):
    pm.obnov_cr()
    p = pm.CR_SLOZKA / "Kluby" / f"{pm._bezpecny_nazev(klub)} – code replacements.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _dalsi_sekunda():
    """Přestupy se řadí podle času na sekundy – další přestup musí mít pozdější čas (time.sleep je v přípravku vypnutý)."""
    t = time.strftime("%Y-%m-%dT%H:%M:%S")
    while time.strftime("%Y-%m-%dT%H:%M:%S") == t:
        pass


def _okno(api, kdo, **zmeny):
    p = {x["jmeno"]: x for x in S.prehled()["osoby"]}[kdo]
    data = {"jmeno": kdo, "skupina": p.get("skupina", ""), "strana": p.get("strana", ""), "popis": p.get("popis", ""),
            "klub": p.get("klub", ""), "cislo": p.get("cislo", ""), "jazyk": "cs", "popisy": {}, "jmena": {}}
    data.update(zmeny)
    r = api("/api/sprava", {"op": "uloz_osobu", "puvodni": kdo, "data": data})
    _dalsi_sekunda()
    return r


def _zaklad(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    osoba("Jan Novak", "Hokej", DATA / "biden.jpg")
    osoba("Petr Svoboda", "Hokej", DATA / "obama.jpg")
    for klub, hraci in {"HC Test": [("10", "Jan Novak"), ("11", "Petr Svoboda")],
                        "HC Hoste": [("17", "Karel Rychly")]}.items():
        (N.SOUPISKY / f"{klub}.csv").write_text("cislo;jmeno;post\n" + "\n".join(f"{c};{j};" for c, j in hraci) + "\n", encoding="utf-8")
    z = pm.nacti_zkratky(); z.update({"HC Test": "T", "HC Hoste": "H"}); pm.uloz_zkratky(z)
    S.nastav_sport_klubu("HC Test", "Hokej"); S.nastav_sport_klubu("HC Hoste", "Hokej")
    _sync()
    for kdo, dalsi in (("lukas", "eva"), ("eva", "petr"), ("petr", "lukas")):
        _prepni(kdo, dalsi); _sync()
    assert _o("Jan Novak") == ("HC Test", "10", "T10")


def test_prestup_s_prejmenovanim_dorazi_ke_kolegum(svet):
    api = Api()
    try:
        _zaklad(svet)
        _okno(api, "Jan Novak", jmeno="Jan Novák", klub="HC Hoste", cislo="7")
        assert _o("Jan Novák") == ("HC Hoste", "7", "H7")
    finally:
        api.stop()
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert _o("Jan Novak") is None or _o("Jan Novak") == _o("Jan Novák")
    assert _o("Jan Novák") == ("HC Hoste", "7", "H7"), _o("Jan Novák")
    assert "Jan Nov" not in _cr("HC Test") and "H7\tJan Novák" in _cr("HC Hoste")
    _sync()
    _prepni("eva", "lukas"); _sync()
    assert _o("Jan Novák") == ("HC Hoste", "7", "H7")
    assert "Jan Nov" not in _cr("HC Test")


def test_dva_prestupy_u_me_a_u_kolegy_plati_novejsi(svet):
    """Lukáš dá Jana do HC Hoste, Eva (ještě bez synchronizace) později do nového klubu HC Treti. U obou HC Treti."""
    api = Api()
    try:
        _zaklad(svet)
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
    finally:
        api.stop()
    _sync()
    _prepni("lukas", "eva")                                  # Eva bez synchronizace
    S.vytvor_klub("HC Treti", "Hokej")
    z = pm.nacti_zkratky(); z["HC Treti"] = "R"; pm.uloz_zkratky(z)
    api = Api()
    try:
        _okno(api, "Jan Novak", klub="HC Treti", cislo="3")
    finally:
        api.stop()
    _sync(); _sync()
    assert _o("Jan Novak") == ("HC Treti", "3", "R3"), f"Eva: {_o('Jan Novak')}"
    _prepni("eva", "lukas"); _sync(); _sync()
    assert _o("Jan Novak") == ("HC Treti", "3", "R3"), f"Lukáš: {_o('Jan Novak')}"
    assert "Jan Novak" not in _cr("HC Hoste") and "Jan Novak" not in _cr("HC Test")
    _prepni("lukas", "petr"); _sync()                          # Petr byl offline
    assert _o("Jan Novak") == ("HC Treti", "3", "R3"), f"Petr: {_o('Jan Novak')}"


def test_cislo_obsazene_u_kolegy(svet):
    """Eva má v HC Hoste navíc Pavla s #7 (jen u sebe); Lukáš dá Janovi v Hostech #7.
    U Evy pak nesmí mít dva hráči v jednom klubu stejné číslo (= stejný kód H7 pro dva lidi)."""
    api = Api()
    try:
        _zaklad(svet)
        _prepni("lukas", "eva")
        S.uloz_osobu(None, {"jmeno": "Pavel Evin", "skupina": "Hokej", "klub": "HC Hoste", "cislo": "7"})
        _prepni("eva", "lukas")
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
    finally:
        api.stop()
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    sedmicky = [j for c, j, _p in S._cti_soupisku("HC Hoste") if c == "7"]
    assert len(sedmicky) <= 1, f"Eva: v HC Hoste má #7 víc hráčů: {sedmicky}"
    assert _o("Jan Novak")[0] == "HC Hoste"


def test_prestup_tam_a_zpet_s_novym_cislem_po_zmene_dresu(svet):
    """CHYBA (střední): správce změní Janovi číslo 10 → 50 (oprava „dres“), Jan pak přestoupí do Hostů a vrátí se
    do HC Test s číslem 8. Po synchronizaci s daty kolegy (opravy.znovu_strukturu) mu stará oprava „dres“
    přepíše číslo zpět na 50 – kód T50 místo T8, a to u všech a pořád dokola."""
    api = Api()
    try:
        _zaklad(svet)
        _okno(api, "Jan Novak", cislo="50")
        assert _o("Jan Novak") == ("HC Test", "50", "T50")
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
        _okno(api, "Jan Novak", klub="HC Test", cislo="8")
        assert _o("Jan Novak") == ("HC Test", "8", "T8")
    finally:
        api.stop()
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    eva = _o("Jan Novak")
    _sync()
    _prepni("eva", "lukas"); _sync(); _sync()
    lukas = _o("Jan Novak")
    assert (eva, lukas) == (("HC Test", "8", "T8"),) * 2, f"Eva {eva}, Lukáš {lukas}"


def test_vraceni_prestupu_spravcem_u_kolegy(svet):
    """CHYBA (střední): Eva dá Jana (T10) do Hostů jako #7, Lukáš to v Editaci → Historie → Přestupy vrátí.
    U všech má být Jan zpět v HC Test s #10 – vrácení ale nese číslo z Hostů (7)."""
    _zaklad(svet)
    _prepni("lukas", "eva")
    api = Api()
    try:
        _okno(api, "Jan Novak", klub="HC Hoste", cislo="7")
    finally:
        api.stop()
    _sync()
    _prepni("eva", "lukas"); _sync()
    assert _o("Jan Novak") == ("HC Hoste", "7", "H7")
    pid = PR.prehled()["prestupy"][0]["id"]
    PR.vrat(pid)
    _dalsi_sekunda()
    _sync()
    lukas = _o("Jan Novak")
    _prepni("lukas", "eva"); _sync(); _sync()
    eva = _o("Jan Novak")
    assert (lukas, eva) == (("HC Test", "10", "T10"),) * 2, f"Lukáš {lukas}, Eva {eva}"
