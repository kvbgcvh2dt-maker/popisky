"""Audit 2 B (23. 12. 2026): integrita sdílené databáze – smazané věci se nesmí vrátit od kolegy, který byl offline
(nebo k novému kolegovi), vlastní fotky se nesmí omylem vést jako „převzaté od kolegů“ (pak by se nikdy neposlaly)."""
import json
import threading
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, sdileni
from popisky.databaze import Databaze
from test_26_spravci_opravy import svet, _prepni, _sync, _uloz, _nacti, _lide  # noqa: F401  (fixture)


def _spravce(g):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    _sync()


def _petr_offline_s_vlastni_fotkou(jmeno):
    """Petr si stáhne vše, přidá k osobě vlastní fotku (jeho balíček v repu ji pak nese i s údaji) a odejde offline."""
    _prepni("lukas", "petr"); _sync()
    S.pridej_fotku(jmeno, "petr.jpg", (DATA / "obama_small.jpg").read_bytes())
    _sync()
    _prepni("petr", "lukas")


def test_prejmenovana_a_pak_smazana_osoba_se_nevrati(svet):
    """Správce přejmenuje Babis → Babiš a pak Babiše smaže. Petr byl offline a v repu má balíček se starým jménem.
    Nový kolega (Eva) ho dřív vzkřísil: filtr převedl „Babis“ na „Babiš“, ale smazání „Babiše“ už nepřevzal."""
    _spravce(svet)
    _petr_offline_s_vlastni_fotkou("Andrej Babis")
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš"}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"})
    _sync()
    S.smaz_osoby(["Andrej Babiš"]); O.zaznamenej("smazat_osobu", {"jmeno": "Andrej Babiš"})
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()          # Eva je nová – stáhne Lukáše i (starého) Petra
    assert not {"Andrej Babis", "Andrej Babiš"} & _lide(), _lide()
    prevod, _z = O.filtr()
    assert prevod("Andrej Babis") is None, prevod("Andrej Babis")
    assert not any(n.get("typ") == "zrusit" for n in Y.nacti_stav().get("moje_navrhy", {}).values())


def test_smazana_strana_se_nevrati_od_offline_kolegy(svet):
    """Správce smaže stranu STAN. Petr byl offline – jeho balíček v repu nese osobu se stranou STAN.
    Kdo jeho balíček stáhne (nový kolega, nebo všichni po vrácení jiné opravy), nesmí stranu dostat zpět."""
    from popisky.databaze import zapis_info, cti_info
    zapis_info(S._slozka_osoby("Joe Biden"), dict(cti_info(S._slozka_osoby("Joe Biden")), strana="STAN"))
    _spravce(svet)
    _petr_offline_s_vlastni_fotkou("Joe Biden")
    S.smaz_stranu("STAN"); O.zaznamenej("strana", {"akce": "smazat", "nazev": "STAN"})
    _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    o = Databaze().osoba("Joe Biden")
    assert o is not None and o.strana == "", o and o.strana
    # Lukáš vrátí nějakou jinou opravu -> stáhne znovu všechny balíčky (i Petrův starý); strana se nesmí vrátit
    _prepni("eva", "lukas")
    O.zaznamenej("smazat_osobu", {"jmeno": "Nikdo Takovy"})
    oid = next(o["id"] for o in Y.nacti_stav()["opravy"].values() if o["typ"] == "smazat_osobu")
    O.vrat(oid)
    _sync(); _sync()
    assert Databaze().osoba("Joe Biden").strana == ""


def test_vlastni_fotka_pridana_behem_slucovani_neni_cizi(svet, monkeypatch):
    """Fotka, kterou fotograf přidá ve chvíli, kdy synchronizace začíná slučovat data kolegy, je JEHO –
    nesmí se zapsat mezi převzaté (ty se nikdy neposílají, kolegové by ji nedostali)."""
    _spravce(svet)
    _prepni("lukas", "eva")
    osoba("Eva Vlastni", "Politici", DATA / "obama.jpg")
    puvodni = sdileni.sloucit
    vlakna = []

    def sloucit_se_soubehem(*a, **k):
        t = threading.Thread(target=S.pridej_fotku, args=("Eva Vlastni", "soubeh.jpg", (DATA / "obama2.jpg").read_bytes()))
        t.start(); t.join(1.0); vlakna.append(t)
        return puvodni(*a, **k)
    monkeypatch.setattr(sdileni, "sloucit", sloucit_se_soubehem)
    _sync()
    for t in vlakna:
        t.join(10)
    assert vlakna, "slučování neproběhlo"
    nova = [f for f in S.fotky_osoby("Eva Vlastni") if f.startswith("soubeh")]
    assert nova
    rel = str((S._slozka_osoby("Eva Vlastni") / nova[0]).relative_to(N.DATABAZE))
    assert rel not in set(Y.nacti_stav().get("cizi", [])), "vlastní fotka je vedená jako převzatá"


def test_prejmenovani_osoby_a_skupiny_zachova_prevzate_fotky(svet):
    """Fotky od kolegů zůstanou „převzaté“ i po přejmenování osoby / skupiny – jinak by je každý kolega
    po přejmenování nahrál do repa znovu jako svoje (repo roste s každou opravou správce)."""
    _spravce(svet)
    _prepni("lukas", "eva"); _sync()
    cizi = set(Y.nacti_stav().get("cizi", []))
    assert any("Joe Biden" in c for c in cizi)
    S.uloz_osobu("Joe Biden", {"jmeno": "Joe R. Biden"}, cast=["jmeno"])
    S.prejmenuj_skupinu("Politici", "Politika")
    cizi = set(Y.nacti_stav().get("cizi", []))
    fotky = [str((S._slozka_osoby("Joe R. Biden") / f).relative_to(N.DATABAZE)) for f in S.fotky_osoby("Joe R. Biden")]
    assert fotky and all(f in cizi for f in fotky), (fotky, sorted(cizi))
    _zip, pocty = sdileni.export_databaze(cil_slozka=N.MEZIPAMET, nazev="t.zip",
                                          vynechat={N.DATABAZE / c for c in cizi})
    assert pocty["fotek"] == 0, pocty


def test_vraceni_smazani_vrati_osobu_z_kose(svet):
    """Všichni jsou aktuální (nikdo nemá zastaralý balíček): „Vrátit“ smazání osoby ji dřív nevrátilo nikde –
    fotky ležely jen v koších. Teď se vrátí z koše u správce i u kolegů."""
    _spravce(svet)
    _prepni("lukas", "eva"); _sync()
    _prepni("eva", "lukas")
    S.smaz_osoby(["Joe Biden"]); O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}); _sync()
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" not in _lide()
    _prepni("eva", "lukas"); _sync()
    oid = next(h["id"] for h in O.prehled()["historie"] if h["typ"] == "smazat_osobu")
    O.vrat(oid)
    assert "Joe Biden" in _lide() and S.fotky_osoby("Joe Biden")
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" in _lide() and S.fotky_osoby("Joe Biden")


def test_obnova_mistni_zalohy_nezrusi_pozdejsi_smazani(svet):
    """Obnova místní zálohy (z doby před smazáním osoby správcem) vrátila smazanou osobu a znovu_zalozene pak
    smazání zrušilo pro všechny. Po obnově se opravy provedou znovu."""
    from popisky import zaloha as Z
    _spravce(svet)
    zaloha, _n = Z.zalohuj()
    S.smaz_osoby(["Joe Biden"]); O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}); _sync()
    Z.obnov(zaloha)
    assert "Joe Biden" not in _lide()
    _sync()
    zruseni = [o for o in Y.nacti_stav()["opravy"].values() if o["typ"] == "zrusit"]
    assert not zruseni, zruseni
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" not in _lide()


def test_obnova_repa_nevrati_vyrizene_navrhy(monkeypatch):
    """Obnova sdílené databáze ze zálohy vracela i návrhy, které správce mezitím schválil / zamítl (a vyřízená
    hlášení) – správci by se ukázaly znovu ke schválení a provedly by se podruhé."""
    from popisky import zaloha_repa as ZR
    from test_84_zaloha_repa import _github
    stav, zapisy, _st = _github(monkeypatch, {"navrhy/aaa.json": b'{"id":"aaa"}', "navrhy/bbb.json": b'{"id":"bbb"}',
                                              "navrhy/ccc.json": b'{"id":"ccc"}', "opravy/x.json": b"{}",
                                              "hlaseni/20261220T100000-h1.json": b"{}", "hlaseni/20261220T100000-h1.zip": b"z"})
    ZR.zalohuj()
    # aaa správce schválil (oprava s navrh_id), bbb zamítl (vyrizene/), ccc někdo smazal; hlášení h1 je vyřízené
    st = Y.nacti_stav(); st.setdefault("opravy", {})["o1"] = {"id": "o1", "typ": "smazat_osobu", "navrh_id": "aaa"}
    Y._uloz_stav(st)
    stav["soubory"] = {"opravy/x.json": b"{}", "vyrizene/bbb.json": b"{}",
                       "hlaseni/historie/20261220T100000-h1.json": b"{}"}
    datum = ZR.seznam()[0]["datum"]
    r = ZR.obnov(datum)
    vraceno = set(zapisy[-1]) if zapisy else set()
    assert vraceno == {"navrhy/ccc.json"}, (vraceno, r)


def test_zmena_behem_synchronizace_se_nahraje(svet, monkeypatch):
    """Fotka přidaná v okně, zatímco synchronizace zpracovává data kolegů, dřív platila za „už nahranou“
    (synchronizace si myslela, že změny přinesli jen kolegové) – kolegové ji nedostali až do další změny."""
    import io, zipfile
    _spravce(svet)
    _prepni("lukas", "eva")
    osoba("Eva Vlastni", "Politici", DATA / "obama.jpg")
    _sync()
    _prepni("eva", "lukas")
    S.pridej_fotku("Joe Biden", "nova.jpg", (DATA / "obama2.jpg").read_bytes()); _sync()
    _prepni("lukas", "eva")
    puvodni = O.znovu_upravy

    def upravy_a_soubezna_fotka():
        t = threading.Thread(target=S.pridej_fotku, args=("Eva Vlastni", "behem.jpg", (DATA / "biden.jpg").read_bytes()))
        t.start(); t.join(20)
        return puvodni()
    monkeypatch.setattr(O, "znovu_upravy", upravy_a_soubezna_fotka)
    Y.synchronizovat(lambda *_: None, vynutit=False)
    s = svet.soubory()
    info = json.loads(svet.bloby[s["clenove/Eva Malá/info.json"]])
    data = b"".join(svet.bloby[s[f"clenove/Eva Malá/{c['nazev']}"]] for c in info["casti"])
    v_repu = any(n.endswith("/behem.jpg") for n in zipfile.ZipFile(io.BytesIO(data)).namelist())
    assert v_repu or Y.mam_zmeny(), "nová fotka není v repu a synchronizace ji považuje za nahranou"


def test_prejmenovani_opravou_zachova_prevzate_fotky(svet):
    """Totéž, když přejmenování přijde jako oprava správce (provádí se uvnitř zpracování oprav, které si drží
    vlastní kopii stavu synchronizace a na konci ji celou uložilo – přesun evidence převzatých tím zmizel)."""
    _spravce(svet)
    _prepni("lukas", "eva"); _sync()
    _prepni("eva", "lukas")
    S.uloz_osobu("Joe Biden", {"jmeno": "Joe R. Biden"}, cast=["jmeno"])
    O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joe R. Biden"}); _sync()
    _prepni("lukas", "eva"); _sync()
    cizi = set(Y.nacti_stav().get("cizi", []))
    fotky = [str((S._slozka_osoby("Joe R. Biden") / f).relative_to(N.DATABAZE)) for f in S.fotky_osoby("Joe R. Biden")]
    assert fotky and all(f in cizi for f in fotky), (fotky, sorted(cizi))
