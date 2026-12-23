"""Audit D (23. 12. 2026): přestupy hráčů – současné chování na jednom počítači (bez sdílení).
Přestup se dělá v okně osoby (Databáze → klik na hráče → Klub + Číslo → Uložit) = op uloz_osobu,
nebo hromadně (op hromadne, jen klub). Testy volají stejné API jako UI.
Testy, které dokazují chybu, na 2.8.3 SELHÁVAJÍ (jsou označené v docstringu „CHYBA“)."""
import json, urllib.request
import pytest
from conftest import N, hlavicky_aplikace
from popisky import sprava as S, prestupy as PR, pm, server
from popisky.databaze import Databaze
from popisky.kody import import_kodu, nacti as nacti_kody, najdi_v_textu


class Api:
    def __init__(self):
        self.srv, self.port = server.spust_server(0)

    def __call__(self, cesta, data=None, chyba_ok=False):
        url = f"http://127.0.0.1:{self.port}{cesta}"
        req = urllib.request.Request(url, headers=hlavicky_aplikace(False)) if data is None else \
            urllib.request.Request(url, json.dumps(data).encode(), hlavicky_aplikace())
        try:
            return json.loads(urllib.request.urlopen(req).read())
        except urllib.error.HTTPError as e:
            if chyba_ok:
                return json.loads(e.read())
            raise

    def stop(self):
        self.srv.shutdown()


@pytest.fixture
def api():
    a = Api()
    yield a
    a.stop()


def _o(jmeno):
    return Databaze().osoby.get(N.normalizuj(jmeno))


def _cr(klub):
    """Obsah souboru Code Replacements klubu (export/Code replacements/Kluby/<klub> – code replacements.txt)."""
    pm.obnov_cr()
    p = pm.CR_SLOZKA / "Kluby" / f"{pm._bezpecny_nazev(klub)} – code replacements.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _vse_cr():
    pm.obnov_cr()
    return {p.name: p.read_text(encoding="utf-8") for p in pm.CR_SLOZKA.rglob("*.txt")}


def _priprav():
    """HC Domácí (V) z kódů PM: Jan Novák 49, Petr Starý 10, trenér VT; HC Hosté (H) s Karlem 17. Oba hokej."""
    import_kodu("V49\tútočník Jan Novák z Domácích\tHC Domácí\nV10\tPetr Starý z Domácích\tHC Domácí\n"
                "VT\ttrenér Josef Trenér z Domácích\tHC Domácí", "kody.txt")
    S.vytvor_klub("HC Hosté", "Hokej")
    S.nastav_sport_klubu("HC Domácí", "Hokej")
    z = pm.nacti_zkratky(); z["HC Hosté"] = "H"; z.setdefault("HC Domácí", "V"); pm.uloz_zkratky(z)
    S.uloz_osobu(None, {"jmeno": "Karel Rychlý", "skupina": "Hokej", "klub": "HC Hosté", "cislo": "17"})
    for j in ("Jan Novák", "Petr Starý", "Josef Trenér"):           # hráči z kódů dostanou složku (skupinu Hokej)
        S.uloz_osobu(j, {"skupina": "Hokej"}, cast=["skupina"])
    o = _o("Jan Novák")
    assert o.klub == "HC Domácí" and o.kod == "V49", (o.klub, o.kod)


def _okno(api, kdo, **zmeny):
    """Stejná data jako okno Upravit osobu (editOsoba): všechna pole vyplněná podle osoby + změny."""
    p = {x["jmeno"]: x for x in S.prehled()["osoby"]}[kdo]
    data = {"jmeno": kdo, "skupina": p.get("skupina", ""), "strana": p.get("strana", ""), "popis": p.get("popis", ""),
            "klub": p.get("klub", ""), "cislo": p.get("cislo", ""), "jazyk": "cs", "popisy": {}, "jmena": {}}
    data.update(zmeny)
    return api("/api/sprava", {"op": "uloz_osobu", "puvodni": kdo, "data": data}, chyba_ok=True)


# ------------------------------------------------------------------ základní přestupy (ověření, mají projít)
def test_prestup_s_novym_cislem_kod_a_cr_obou_klubu(api):
    _priprav()
    r = _okno(api, "Jan Novák", klub="HC Hosté", cislo="7")
    assert "chyba" not in r, r
    o = _o("Jan Novák")
    assert (o.klub, o.cislo, o.kod) == ("HC Hosté", "7", "H7")
    assert "Domácích" not in (o.pm or "")
    assert "Jan Novák" not in _cr("HC Domácí")                  # ve starém klubu v CR nezůstal
    assert "H7\tJan Novák\tHC Hosté" in _cr("HC Hosté")
    sport_cr = _vse_cr()["Hokej – code replacements.txt"]
    assert sport_cr.count("Jan Novák") == 1 and "V49" not in sport_cr


def test_prestup_bez_cisla_v_okne_necha_stare_cislo(api):
    _priprav()
    r = _okno(api, "Jan Novák", klub="HC Hosté", cislo="")
    assert "chyba" not in r, r
    o = _o("Jan Novák")
    assert (o.klub, o.cislo, o.kod) == ("HC Hosté", "49", "H49")


def test_prestup_na_obsazene_cislo_odmitne_a_nic_nerozbije(api):
    _priprav()
    r = _okno(api, "Jan Novák", klub="HC Hosté", cislo="17")
    assert "17" in r.get("chyba", "") and "Karel" in r.get("chyba", "")
    o = _o("Jan Novák")
    assert (o.klub, o.cislo, o.kod) == ("HC Domácí", "49", "V49")
    assert "Jan Novák" in _cr("HC Domácí")


def test_hromadny_prestup_obsazene_cislo_jen_chyba_u_jednoho(api):
    """Hromadná úprava (výběr více hráčů → Klub): číslo se nedá zadat, obsazené = hráč zůstane ve starém klubu."""
    _priprav()
    S.uloz_osobu("Karel Rychlý", {"cislo": "10"}, cast=["cislo"])         # Karel v Hostech má desítku
    r = api("/api/sprava", {"op": "hromadne", "jmena": ["Jan Novák", "Petr Starý"], "zmeny": {"klub": "HC Hosté", "jazyk": "cs"}})
    assert r["upraveno"] == 1 and len(r["chyby"]) == 1 and "10" in r["chyby"][0]
    assert _o("Jan Novák").klub == "HC Hosté" and _o("Petr Starý").klub == "HC Domácí"


def test_zpet_do_puvodniho_klubu(api):
    _priprav()
    _okno(api, "Jan Novák", klub="HC Hosté", cislo="7")
    r = _okno(api, "Jan Novák", klub="HC Domácí", cislo="49")
    assert "chyba" not in r, r
    o = _o("Jan Novák")
    assert (o.klub, o.cislo, o.kod) == ("HC Domácí", "49", "V49")
    assert "Jan Novák" not in _cr("HC Hosté")
    assert _cr("HC Domácí").count("Jan Novák") == 1


def test_prestup_a_prejmenovani_naraz(api):
    _priprav()
    r = _okno(api, "Jan Novák", jmeno="Jan Novák ml.", klub="HC Hosté", cislo="8")
    assert "chyba" not in r, r
    db = Databaze()
    assert N.normalizuj("Jan Novák") not in db.osoby
    o = db.osoby[N.normalizuj("Jan Novák ml.")]
    assert (o.klub, o.kod) == ("HC Hosté", "H8")
    assert all("Jan Novák" not in json.dumps(z, ensure_ascii=False) for z in nacti_kody().values())


def test_stary_kod_v_akci_stareho_klubu_uz_nenajde_hrace(api):
    """Popisek akce se starým klubem: kód V49 (z doby před přestupem) už Jana nenajde, H49 v akci Hostů ano."""
    _priprav()
    _okno(api, "Jan Novák", klub="HC Hosté", cislo="")
    db = Databaze()
    assert N.normalizuj("Jan Novák") not in najdi_v_textu("Střílí \\V49\\.", db, kluby={"HC Domácí"})
    assert najdi_v_textu("Střílí \\H49\\.", db, kluby={"HC Hosté"}) == [N.normalizuj("Jan Novák")]


def test_novejsi_prestup_vyhraje_bez_ohledu_na_poradi_doruceni():
    _priprav()
    novy = {"id": "aa00000000000002", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "cislo": "5",
            "sport": "Hokej", "kdo": "Eva", "kdy": "2026-12-22T12:00:00"}
    stary = {"id": "aa00000000000001", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Třetí", "cislo": "3",
             "sport": "Hokej", "kdo": "Petr", "kdy": "2026-12-22T09:00:00"}
    PR.prijmi([novy]); PR.proved_vse()
    PR.prijmi([stary]); PR.proved_vse()                       # starší přišel později – nesmí přebít
    o = _o("Jan Novák")
    assert (o.klub, o.cislo) == ("HC Hosté", "5")
    assert all(j != "Jan Novák" for kl in S._kluby() if kl != "HC Hosté" for _c, j, _p in S._cti_soupisku(kl))


# ------------------------------------------------------------------ nálezy (CHYBA = na 2.8.3 selhává)
def test_vraceni_prestupu_vrati_i_puvodni_cislo():
    """CHYBA (střední): Vrátit přestup (Editace → Historie → Přestupy → Vrátit) vrátí hráče do starého klubu
    s číslem z NOVÉHO klubu. Jan V49 → Hosté #7 → Vrátit → v Domácích má #7 (kód V7 místo V49).
    prestupy.vrat volá presun(jmeno, z) bez čísla a záznam přestupu původní číslo neuchovává."""
    _priprav()
    PR.prijmi([{"id": "bb00000000000001", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "cislo": "7",
                "sport": "Hokej", "kdo": "Eva", "kdy": "2026-12-22T10:00:00"}])
    PR.proved_vse()
    assert (_o("Jan Novák").klub, _o("Jan Novák").cislo) == ("HC Hosté", "7")
    PR.vrat("bb00000000000001")
    o = _o("Jan Novák")
    assert o.klub == "HC Domácí"
    assert (o.cislo, o.kod) == ("49", "V49"), f"po vrácení přestupu má Jan #{o.cislo} / kód {o.kod} (čekal jsem 49 / V49)"


def test_vraceni_prestupu_obsazene_cislo_hrac_nezmizi_z_cr():
    """CHYBA (střední): když se mezitím do starého klubu dostal jiný hráč s „novým“ číslem Jana,
    vrácení ho dá do klubu bez čísla → bez kódu → v CR souboru starého klubu chybí úplně."""
    _priprav()
    PR.prijmi([{"id": "bb00000000000002", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "cislo": "10",
                "sport": "Hokej", "kdo": "Eva", "kdy": "2026-12-22T10:00:00"}])
    PR.proved_vse()                                            # v Hostech #10 (volné), v Domácích #10 má Petr
    PR.vrat("bb00000000000002")
    assert _o("Jan Novák").klub == "HC Domácí"
    assert "Jan Novák" in _cr("HC Domácí"), "Jan je po vrácení v klubu, ale v CR souboru pro PM chybí (nemá kód)"


def test_prestup_do_klubu_jineho_sportu_zmeni_skupinu(api):
    """CHYBA (drobná/střední): hokejista přestoupí do fotbalového klubu – v okně osoby zůstane skupina Hokej
    (#eKl.onchange doplní sport jen do PRÁZDNÉ skupiny, uloz_osobu taky). Hráč je pak „Hokej“ v klubu „Fotbal“:
    v akci se skupinou Fotbal bez týmů ho rozpoznávání nehledá (zpracovani._sestav_galerii: skupina nebo klub akce)."""
    _priprav()
    S.vytvor_klub("FC Fotbal", "Fotbal")
    z = pm.nacti_zkratky(); z["FC Fotbal"] = "F"; pm.uloz_zkratky(z)
    r = _okno(api, "Jan Novák", klub="FC Fotbal", cislo="9")
    assert "chyba" not in r, r
    o = _o("Jan Novák")
    assert (o.klub, o.kod) == ("FC Fotbal", "F9")
    assert o.skupina == "Fotbal", f"po přestupu do fotbalového klubu je skupina {o.skupina!r}"


def test_hromadny_prestup_do_jineho_sportu_zmeni_skupinu(api):
    """CHYBA (drobná/střední): totéž při hromadném přestupu (pole skupina „beze změny“)."""
    _priprav()
    S.vytvor_klub("FC Fotbal", "Fotbal")
    api("/api/sprava", {"op": "hromadne", "jmena": ["Jan Novák"], "zmeny": {"klub": "FC Fotbal", "jazyk": "cs"}})
    o = _o("Jan Novák")
    assert o.klub == "FC Fotbal" and o.skupina == "Fotbal", (o.klub, o.skupina)


def test_prestup_trenera_zustane_v_cr_noveho_klubu(api):
    """CHYBA (drobná): trenér (kód VT z PM, bez čísla) po přestupu do Hostů nemá žádný kód a není v žádném CR
    souboru – sprava._do_klubu_bez_cisla založí záznam s kod="" a pm.export_kodu bere jen lidi s kódem."""
    _priprav()
    assert "VT\ttrenér Josef Trenér z Domácích" in _cr("HC Domácí")
    r = _okno(api, "Josef Trenér", klub="HC Hosté", cislo="")
    assert "chyba" not in r, r
    o = _o("Josef Trenér")
    assert o.klub == "HC Hosté"
    assert "Josef Trenér" not in _cr("HC Domácí")
    assert "Josef Trenér" in _cr("HC Hosté"), f"trenér po přestupu chybí v CR Hostů (kód {o.kod!r})"


def test_zpet_do_puvodniho_klubu_zachova_text_z_pm():
    """PODEZŘENÍ → ověřeno (drobná): po přestupu tam a zpět zmizí původní text z PM („útočník … z Domácích“)
    i funkce „útočník“ ze soupisky klubu – záznam v .kody.json se při odchodu smaže a při návratu nevrátí."""
    _priprav()
    pred = _o("Petr Starý")
    assert "Domácích" in (pred.pm or "")
    S.uloz_osobu("Petr Starý", {"klub": "HC Hosté", "cislo": "33"}, cast=["klub", "cislo"])
    S.uloz_osobu("Petr Starý", {"klub": "HC Domácí", "cislo": "10"}, cast=["klub", "cislo"])
    po = _o("Petr Starý")
    assert (po.klub, po.kod) == ("HC Domácí", "V10")
    assert po.pm == pred.pm, f"text pro PM před {pred.pm!r}, po návratu {po.pm!r}"
