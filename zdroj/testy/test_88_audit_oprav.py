"""Audit 2.7.8: každá úprava databáze (správce Lukáš) se musí správně projevit u kolegy (Eva) a nesmí se vrátit
po dalších synchronizacích – osoby, fotky, naučené tváře, kluby, skupiny, strany, kódy pro PM."""
import base64, json, shutil, urllib.request
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conftest import N, DATA, osoba, akce, do_vstupu, hlavicky_aplikace
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S, server, pm
from popisky.databaze import Databaze, normalizuj, nacti_naucene
from test_19_synchronizace import FalesnyGitHub
from test_26_spravci_opravy import SKLAD, _prepni, _sync, _uloz

PROBLEMY = []


def ocekavej(podminka, popis):
    if not podminka:
        PROBLEMY.append(popis)


class Api:
    def __init__(self):
        self.srv = None

    def __call__(self, cesta, data=None):
        if self.srv is None:
            self.srv, self.port = server.spust_server(0)
        url = f"http://127.0.0.1:{self.port}{cesta}"
        req = urllib.request.Request(url, headers=hlavicky_aplikace(False)) if data is None else \
            urllib.request.Request(url, json.dumps(data).encode(), hlavicky_aplikace())
        return json.loads(urllib.request.urlopen(req).read())

    def stop(self):
        if self.srv:
            self.srv.shutdown(); self.srv = None


def stav():
    """Co vidí uživatel: osoby (jméno → skupina, klub, číslo, strana, funkce, počet fotek), kluby, skupiny, kódy."""
    db = Databaze()
    p = S.prehled()
    osoby = {o.jmeno: {"skupina": o.skupina, "klub": o.klub or "", "cislo": str(o.cislo or ""), "strana": o.strana or "",
                       "popis": o.popis or "", "fotek": len(o.reference), "kod": o.kod or ""} for o in db.osoby.values()}
    from popisky.databaze import vyrezy_osoby
    return {"osoby": osoby, "kluby": {k["nazev"]: k for k in p["kluby"]},
            "skupiny": {s["nazev"] if isinstance(s, dict) else s for s in p.get("skupiny", [])},
            "strany": set(p.get("strany", []) and [x["nazev"] if isinstance(x, dict) else x for x in p["strany"]]),
            "zkratky": pm.nacti_zkratky(), "naucene": {k: len(vyrezy_osoby(k, "plus")) for k in db.osoby}}


@pytest.fixture
def svet(monkeypatch):
    shutil.rmtree(SKLAD, ignore_errors=True)
    PROBLEMY.clear()
    g = FalesnyGitHub()
    monkeypatch.setattr(Y, "_pozadavek", g)
    monkeypatch.setattr(Y.time, "sleep", lambda *_: None)
    root = Ed25519PrivateKey.generate()
    pub = base64.b64encode(root.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: pub)
    g.pem = root.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    Y.uloz_klic("github_pat_TESTOVACI_KLIC_1234567890")
    for kdo in ("eva", "petr", "lukas"):
        N.vytvor_slozky()
        N.nastav_hodnotu("SDILENI_REPO", "kolegove/popisky-databaze")
        N.nastav_hodnotu("SDILENI_JMENO", {"lukas": "Lukáš Kaboň", "eva": "Eva Malá", "petr": "Petr Novák"}[kdo])
        if kdo != "lukas":
            _uloz(kdo)
    yield g
    Y.uloz_klic("")
    shutil.rmtree(SKLAD, ignore_errors=True)


def test_audit_vsech_uprav(svet):
    g = svet
    api = Api()
    try:
        _scenar(g, api)
    finally:
        api.stop()
    print("\n".join(["PROBLEMY:"] + PROBLEMY))
    assert not PROBLEMY, "\n" + "\n".join(PROBLEMY)


def _kolo(api, kdo_ted, kdo_dal):
    api.stop(); _sync(); _prepni(kdo_ted, kdo_dal); _sync()


def _scenar(g, api):
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň"))
    # ---------- výchozí data u Lukáše
    osoba("Andrej Babis", "Politici", DATA / "obama.jpg", strana="ANO", popis="poslanec")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", strana="ODS")
    osoba("Petr Smazany", "Politici", DATA / "obama2.jpg", strana="STAN")
    osoba("Ondra Dvojnik", "Politici", DATA / "obama2.jpg")
    osoba("Ondrej Dvojnik", "Politici", DATA / "obama.jpg")
    osoba("Jan Novak", "Hokej", DATA / "biden.jpg")
    osoba("Karel Stary", "Skupina Stara", DATA / "obama.jpg")
    osoba("Pavel Pryc", "Skupina Smaz", DATA / "obama2.jpg")
    for klub, hraci in {"HC Test": [("10", "Jan Novak"), ("11", "Petr Svoboda")],
                        "Stary Klub": [("7", "Tomas Stary")],
                        "Klub Zdroj": [("21", "Lukas Zdroj")],
                        "Klub Smaz": [("5", "Martin Smaz")]}.items():
        (N.SOUPISKY / f"{klub}.csv").write_text("\n".join(f"{c};{j}" for c, j in hraci) + "\n", encoding="utf-8")
    z = pm.nacti_zkratky(); z.update({"HC Test": "T", "Stary Klub": "S"}); pm.uloz_zkratky(z)
    # naučená tvář Bidena
    from popisky.zpracovani import Popisovac, naucit
    def zpracuj(a, f, **kw):
        p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); r = p.zpracuj(f); p.zavri(); return r
    from popisky.metadata import ExifTool
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "two_people.jpg")
    zpracuj(a, f, na_miste=True)
    et = ExifTool(); et.zapis(f, popisek="Na snímku zleva Andrej Babis a Joe Biden."); et.zavri()
    naucit(hlaseni=lambda *_: None)
    _sync()
    _prepni("lukas", "eva"); _sync()
    e0 = stav()
    ocekavej({"Andrej Babis", "Joe Biden", "Jan Novak", "Tomas Stary"} <= set(e0["osoby"]), f"Eva nedostala výchozí osoby: {sorted(e0['osoby'])}")
    ocekavej("Stary Klub" in e0["kluby"], f"Eva nedostala kluby: {sorted(e0['kluby'])}")
    ocekavej(e0["naucene"].get(normalizuj("Joe Biden"), 0) >= 1, f"Eva nedostala naučenou tvář Bidena: {e0['naucene']}")
    ocekavej(e0["zkratky"].get("HC Test") == "T", f"Eva nemá zkratku HC Test: {e0['zkratky']}")
    _prepni("eva", "petr"); _sync()                    # Petr si vše stáhne a pak bude dlouho offline
    ocekavej("Stary Klub" in stav()["kluby"], "Petr nedostal výchozí data")
    _prepni("petr", "lukas"); _sync()

    # ---------- Lukáš (správce) provede všechny úpravy přes API jako v okně
    L = stav()
    api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Andrej Babis",
                        "data": {"jmeno": "Andrej Babiš", "skupina": "Politici", "strana": "ANO", "popis": "premiér"}})
    api("/api/sprava", {"op": "smaz_osoby", "jmena": ["Petr Smazany"]})
    api("/api/sprava", {"op": "slouc_osoby", "z": "Ondra Dvojnik", "do": "Ondrej Dvojnik"})
    fotky_b = S.fotky_osoby("Joe Biden")
    api("/api/sprava", {"op": "pridej_fotku", "jmeno": "Joe Biden", "nazev": "nova.jpg",
                        "data": base64.b64encode((DATA / "obama2.jpg").read_bytes()).decode()})
    api("/api/sprava", {"op": "smaz_fotku", "jmeno": "Joe Biden", "soubor": fotky_b[0] if isinstance(fotky_b[0], str) else fotky_b[0]["soubor"]})
    nau = S.naucene_osoby("Joe Biden")
    vid = (nau.get("plus") or [None])[0]
    if vid:
        api("/api/sprava", {"op": "zapomen_vyrez", "jmeno": "Joe Biden", "typ": "plus", "id": vid})
    else:
        PROBLEMY.append(f"(test) Biden nemá naučenou tvář k zapomenutí: {nau}")
    api("/api/sprava", {"op": "prejmenuj_klub", "stary": "Stary Klub", "novy": "Novy Klub"})
    api("/api/sprava", {"op": "sluc", "typ": "klub", "zdroj": "Klub Zdroj", "cil": "HC Test"})
    api("/api/sprava", {"op": "smaz_klub", "nazev": "Klub Smaz", "i_hrace": True})
    api("/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": "H"})
    api("/api/sprava", {"op": "prejmenuj_skupinu", "stary": "Skupina Stara", "novy": "Skupina Nova"})
    api("/api/sprava", {"op": "smaz_skupinu", "nazev": "Skupina Smaz"})
    api("/api/sprava", {"op": "prejmenuj_stranu", "stary": "ODS", "novy": "ODS nova"})
    api("/api/sprava", {"op": "smaz_stranu", "nazev": "STAN"})
    api("/api/sprava", {"op": "sport_klubu", "klub": "Novy Klub", "sport": "Fotbal"})
    api("/api/sprava", {"op": "typ_skupiny", "skupina": "Skupina Nova", "typ": "jednotlivci"})
    api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Jan Novak",
                        "data": {"jmeno": "Jan Novak", "skupina": "Hokej", "klub": "HC Test", "cislo": "99"}})
    L1 = stav()

    def kontrola(kdo, st):
        os_ = st["osoby"]
        ocekavej("Andrej Babiš" in os_ and "Andrej Babis" not in os_, f"{kdo}: přejmenování Babis→Babiš: {[x for x in os_ if 'Andrej' in x]}")
        ocekavej(os_.get("Andrej Babiš", {}).get("popis") == "premiér", f"{kdo}: funkce Babiše: {os_.get('Andrej Babiš')}")
        ocekavej("Petr Smazany" not in os_, f"{kdo}: smazaná osoba se vrátila")
        ocekavej("Ondra Dvojnik" not in os_ and os_.get("Ondrej Dvojnik", {}).get("fotek", 0) >= 2, f"{kdo}: sloučení Ondra→Ondrej: {[(x, os_[x]) for x in os_ if 'Dvojnik' in x]}")
        ocekavej(os_.get("Joe Biden", {}).get("fotek") == 1, f"{kdo}: fotky Bidena (přidaná +1, smazaná -1 = 1): {os_.get('Joe Biden')}")
        ocekavej(st["naucene"].get(normalizuj("Joe Biden"), 0) == 0, f"{kdo}: zapomenutá naučená tvář Bidena: {st['naucene'].get(normalizuj('Joe Biden'))}")
        ocekavej("Novy Klub" in st["kluby"] and "Stary Klub" not in st["kluby"], f"{kdo}: přejmenování klubu: {sorted(st['kluby'])}")
        ocekavej(os_.get("Tomas Stary", {}).get("klub") == "Novy Klub", f"{kdo}: hráč přejmenovaného klubu: {os_.get('Tomas Stary')}")
        ocekavej(st["zkratky"].get("Novy Klub") == "S" and "Stary Klub" not in st["zkratky"], f"{kdo}: zkratka přejmenovaného klubu: {st['zkratky']}")
        ocekavej("Klub Zdroj" not in st["kluby"] and os_.get("Lukas Zdroj", {}).get("klub") == "HC Test", f"{kdo}: sloučení klubů: {sorted(st['kluby'])} {os_.get('Lukas Zdroj')}")
        ocekavej("Klub Smaz" not in st["kluby"] and "Martin Smaz" not in os_, f"{kdo}: smazaný klub: {sorted(st['kluby'])} {os_.get('Martin Smaz')}")
        ocekavej(st["zkratky"].get("HC Test") == "H", f"{kdo}: změna zkratky HC Test T→H: {st['zkratky']}")
        ocekavej(os_.get("Petr Svoboda", {}).get("kod") == "H11", f"{kdo}: kód hráče po změně zkratky: {os_.get('Petr Svoboda')}")
        ocekavej(os_.get("Karel Stary", {}).get("skupina") == "Skupina Nova" and "Skupina Stara" not in st["skupiny"], f"{kdo}: přejmenování skupiny: {sorted(st['skupiny'])} {os_.get('Karel Stary')}")
        ocekavej("Skupina Smaz" not in st["skupiny"], f"{kdo}: smazaná skupina: {sorted(st['skupiny'])} {os_.get('Pavel Pryc')}")
        ocekavej(os_.get("Joe Biden", {}).get("strana") == "ODS nova", f"{kdo}: přejmenování strany: {os_.get('Joe Biden')}")
        ocekavej(not any(o.get("strana") == "STAN" for o in os_.values()), f"{kdo}: smazaná strana STAN")
        ocekavej(os_.get("Jan Novak", {}).get("cislo") == "99", f"{kdo}: změna čísla dresu: {os_.get('Jan Novak')}")
        from popisky import sporty as SPT
        ocekavej(SPT.sport_klubu("Novy Klub")[0] == "Fotbal", f"{kdo}: sport klubu: {SPT.sport_klubu('Novy Klub')}")
        ocekavej(SPT.typ_skupiny("Skupina Nova") == "jednotlivci", f"{kdo}: typ skupiny: {SPT.typ_skupiny('Skupina Nova')}")

    kontrola("Lukáš hned", L1)
    _kolo(api, "lukas", "eva")
    kontrola("Eva po synchronizaci", stav())
    _sync(); _sync()
    kontrola("Eva po další synchronizaci", stav())
    _kolo(api, "eva", "lukas"); _sync()
    kontrola("Lukáš po synchronizaci s Evou", stav())
    _kolo(api, "lukas", "eva")
    kontrola("Eva na konci", stav())
    # ---------- Petr byl celou dobu offline (má stará data) – po synchronizaci má vše správně a nic nevrátí
    _prepni("eva", "petr"); _sync()
    kontrola("Petr po návratu", stav())
    _sync()
    _prepni("petr", "lukas"); _sync()
    kontrola("Lukáš po návratu Petra", stav())
    _prepni("lukas", "eva"); _sync()
    kontrola("Eva po návratu Petra", stav())

    # ---------- Eva (není správce) přejmenuje klub → návrh; Lukáš schválí → platí u všech
    r = api("/api/sprava", {"op": "prejmenuj_klub", "stary": "Novy Klub", "novy": "Novy Klub Ostrava"})
    ocekavej(r.get("sdileni") == "navrh", f"Eva: přejmenování klubu má být návrh: {r}")
    _kolo(api, "eva", "lukas")
    navrhy = list(Y.nacti_stav().get("navrhy", {}).values())
    ocekavej(any(n.get("typ") == "klub" for n in navrhy), f"Lukáš nevidí návrh od Evy: {navrhy}")
    for n in navrhy:
        O.schval_navrh(n)
    ocekavej("Novy Klub Ostrava" in stav()["kluby"] and "Novy Klub" not in stav()["kluby"], f"Lukáš po schválení: {sorted(stav()['kluby'])}")
    for kdo, dalsi in (("lukas", "petr"), ("petr", "eva"), ("eva", "lukas")):
        _kolo(api, kdo, dalsi)
        k = stav()["kluby"]
        ocekavej("Novy Klub Ostrava" in k and "Novy Klub" not in k, f"{dalsi} po schválení návrhu: {sorted(k)}")
    # ---------- hromadná úprava (strana, skupina) a přestup hráče do jiného klubu s novým číslem
    api("/api/sprava", {"op": "hromadne", "jmena": ["Ondrej Dvojnik", "Joe Biden"], "zmeny": {"strana": "TOP 09"}})
    api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Petr Svoboda",
                        "data": {"jmeno": "Petr Svoboda", "skupina": "Hokej", "klub": "Novy Klub Ostrava", "cislo": "8"}})
    api("/api/sprava", {"op": "hromadne", "jmena": ["Karel Stary"], "zmeny": {"skupina": "Politici"}})
    for kdo, dalsi in (("lukas", "petr"), ("petr", "eva"), ("eva", "lukas"), ("lukas", "eva")):
        _kolo(api, kdo, dalsi)
        o = stav()["osoby"]
        ocekavej(o.get("Ondrej Dvojnik", {}).get("strana") == "TOP 09" and o.get("Joe Biden", {}).get("strana") == "TOP 09",
                 f"{dalsi}: hromadná změna strany: {o.get('Ondrej Dvojnik')} {o.get('Joe Biden')}")
        ocekavej(o.get("Petr Svoboda", {}).get("klub") == "Novy Klub Ostrava" and o.get("Petr Svoboda", {}).get("cislo") == "8",
                 f"{dalsi}: přestup hráče: {o.get('Petr Svoboda')}")
        ocekavej(o.get("Karel Stary", {}).get("skupina") == "Politici", f"{dalsi}: hromadná změna skupiny: {o.get('Karel Stary')}")
    api.stop()
