"""Správci a opravy pro všechny: Lukáš (hlavní správce), Petr (kolega → zástupce), Eva (kolega).
Ověřuje podpisy, návrhy, schválení, přejmenování/sloučení/smazání u všech a ochranu proti podvržení."""
import base64, json, shutil
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, spravci as SP, opravy as O, sprava as S
from popisky.duplicity import najdi, podobna_jmena
from test_19_synchronizace import FalesnyGitHub

SKLAD = N.KOREN.parent / "spravci_lide"
POLOZKY = [N.DATABAZE, Y.STAV, SP.LOKALNI, SP.MUJ_SOUBOR, N.NASTAVENI_SOUBOR]


def _uloz(kdo):
    d = SKLAD / kdo
    shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    for i, p in enumerate(POLOZKY):
        if p.exists():
            shutil.move(str(p), d / str(i))


def _nacti(kdo):
    d = SKLAD / kdo
    for i, p in enumerate(POLOZKY):
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
        if (d / str(i)).exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(d / str(i)), p)
    Y._klic_cache["v"] = None
    N.vytvor_slozky()


def _prepni(z, na):
    _uloz(z); _nacti(na)


def _sync():
    Y.synchronizovat(lambda *_: None, vynutit=True)


def _lide():
    return {o["jmeno"] for o in S.prehled()["osoby"]}


@pytest.fixture
def svet(monkeypatch):
    shutil.rmtree(SKLAD, ignore_errors=True)
    g = FalesnyGitHub()
    monkeypatch.setattr(Y, "_pozadavek", g)
    monkeypatch.setattr(Y.time, "sleep", lambda *_: None)
    root = Ed25519PrivateKey.generate()
    pub = base64.b64encode(root.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: pub)
    pem = root.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    Y.uloz_klic("github_pat_TESTOVACI_KLIC_1234567890")
    for kdo in ("eva", "petr", "lukas"):
        N.vytvor_slozky()
        N.nastav_hodnotu("SDILENI_REPO", "kolegove/popisky-databaze")
        N.nastav_hodnotu("SDILENI_JMENO", {"lukas": "Lukáš Kaboň", "petr": "Petr Novák", "eva": "Eva Malá"}[kdo])
        if kdo != "lukas":
            _uloz(kdo)
    # Lukáš má Babiše (bez diakritiky – omyl) a Obamu
    osoba("Andrej Babis", "Politici", DATA / "obama.jpg")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    g.pem = pem
    yield g
    Y.uloz_klic("")
    shutil.rmtree(SKLAD, ignore_errors=True)


def test_cely_scenar(svet):
    g = svet
    # --- Lukáš se stane hlavním správcem (jednou se ověří hlavním klíčem)
    obj = SP.zalozit_hlavniho(g.pem, "Lukáš Kaboň")
    O.do_fronty(SP.SOUBOR_REPO, obj)
    assert SP.jsem_spravce() and SP.jsem_hlavni()
    _sync()
    assert "spravci.json" in g.soubory()

    # --- Petr stáhne vše; správcem není; přejmenuje Babise → návrh
    _prepni("lukas", "petr")
    _sync()
    assert "Andrej Babis" in _lide() and not SP.jsem_spravce()
    assert SP.seznam()["spravci"][0]["jmeno"] == "Lukáš Kaboň"
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"}) == "navrh"
    _sync()
    assert any(k.startswith("navrhy/") for k in g.soubory())
    assert "Andrej Babis" not in _lide() and "Andrej Babiš" in _lide()     # starý název se mu nevrátil

    # --- Petr zkusí podvrhnout „opravu“ podepsanou svým klíčem (není správce) → ignoruje se
    falesna = SP.podepis({"id": "falesna01", "typ": "smazat_osobu", "data": {"jmeno": "Joe Biden"},
                          "kdo": "Petr", "kdy": "2026-12-13T10:00:00"}, SP.muj_klic(vytvorit=True))
    O.do_fronty("opravy/20261213T100000-falesna01.json", falesna)
    _sync()

    # --- Lukáš: falešnou opravu ignoruje, návrh schválí
    _prepni("petr", "lukas")
    _sync()
    assert "Joe Biden" in _lide()                                          # podvrh nefungoval
    navrhy = Y.nacti_stav()["navrhy"]
    assert len(navrhy) == 1
    O.schval_navrh(next(iter(navrhy.values())))
    assert "Andrej Babiš" in _lide() and "Andrej Babis" not in _lide()
    _sync()
    assert not any(k.startswith("navrhy/") for k in g.soubory())
    hist = O.prehled()["historie"]
    assert hist[0]["typ"] == "prejmenovat" and hist[0]["navrhl"] == "Petr Novák" and hist[0]["kdo"] == "Lukáš Kaboň"

    # --- Eva (nový kolega) dostane rovnou správný stav – bez duplicity
    _prepni("lukas", "eva")
    _sync()
    assert "Andrej Babiš" in _lide() and "Andrej Babis" not in _lide()

    # --- Petr požádá o správcovství, Lukáš schválí
    _prepni("eva", "petr")
    _sync()
    assert Y.nacti_stav().get("moje_navrhy") == {}                           # vyřízený návrh zapomenut
    z = SP.zadost("Petr Novák")
    O.do_fronty("zadosti/Petr Novák.json", z)
    _sync()
    _prepni("petr", "lukas")
    _sync()
    zadosti = Y.nacti_stav()["zadosti"]
    assert list(zadosti) == ["Petr Novák"]
    O.do_fronty(SP.SOUBOR_REPO, SP.pridat("Petr Novák", zadosti["Petr Novák"]["klic"]))
    O.do_fronty("zadosti/Petr Novák.json", None)
    _sync()

    # --- Petr je zástupce: smaže Bidena pro všechny; Lukáše odebrat nemůže
    _prepni("lukas", "petr")
    _sync()
    assert SP.jsem_spravce() and not SP.jsem_hlavni()
    with pytest.raises(SP.ChybaSpravcu):
        SP.odebrat(SP.seznam()["spravci"][0]["klic"])
    S.smaz_osoby(["Joe Biden"])
    assert O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}) == "oprava"
    _sync()

    # --- Lukáš i Eva: Biden zmizel a nevrátí se ani z balíčků kolegů
    _prepni("petr", "lukas")
    _sync(); _sync()
    assert "Joe Biden" not in _lide()
    _prepni("lukas", "eva")
    _sync(); _sync()
    assert "Joe Biden" not in _lide() and "Andrej Babiš" in _lide()

    # --- Lukáš vrátí smazání → Biden se vrátí (z dat, která mají kolegové)
    _prepni("eva", "lukas")
    oid = next(h["id"] for h in O.prehled()["historie"] if h["typ"] == "smazat_osobu")
    O.vrat(oid)
    _sync()
    _prepni("lukas", "eva")
    _sync()
    assert "Joe Biden" in _lide()


def test_stary_seznam_spravcu_nejde_podstrcit(svet):
    g = svet
    v1 = SP.zalozit_hlavniho(g.pem, "Lukáš")
    novy = Ed25519PrivateKey.generate()
    pk = base64.b64encode(novy.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    v2 = SP.pridat("Zástupce", pk)
    assert SP.seznam()["verze"] == 2
    assert not SP.prijmi(v1)                                   # starší podepsaná verze se nepřijme
    upraveny = dict(v2, verze=3, spravci=v2["spravci"] + [{"jmeno": "Útočník", "klic": pk, "hlavni": True}])
    assert not SP.prijmi(upraveny)                             # změněný obsah = neplatný podpis
    cizi = Ed25519PrivateKey.generate()
    assert not SP.prijmi(SP.podepis({"verze": 9, "spravci": []}, cizi))     # podpis cizím klíčem


def test_spatny_pem_odmitnut(svet):
    jiny = Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                      serialization.NoEncryption())
    with pytest.raises(SP.ChybaSpravcu):
        SP.zalozit_hlavniho(jiny, "X")
    with pytest.raises(SP.ChybaSpravcu):
        SP.zalozit_hlavniho(b"nesmysl", "X")


def test_slouceni_a_duplicity(svet):
    osoba("Babiš Andrej", "Politici", DATA / "obama2.jpg")
    d = najdi()
    par = next(x for x in d if {x["a"], x["b"]} == {"Andrej Babis", "Babiš Andrej"})
    assert par["duvod"] == "stejne" and par["tvare"] is not None and par["tvare"] > 0.5
    assert podobna_jmena("Andrej Babiš") and "Andrej Babis" in podobna_jmena("Andrej Babiš")
    cil = S.slouc_osoby("Babiš Andrej", "Andrej Babis")
    assert cil == "Andrej Babis" and "Babiš Andrej" not in _lide()
    assert len(S.fotky_osoby("Andrej Babis")) == 2
    from popisky.duplicity import nejsou_stejni
    osoba("Petr Pavel", "Politici", DATA / "biden.jpg"); osoba("Pavel Petr", "Politici", DATA / "obama.jpg")
    assert any({x["a"], x["b"]} == {"Petr Pavel", "Pavel Petr"} for x in najdi())
    nejsou_stejni("Petr Pavel", "Pavel Petr")
    assert not any({x["a"], x["b"]} == {"Petr Pavel", "Pavel Petr"} for x in najdi())


def test_smazani_jedne_tvare_pro_vsechny(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    osoba("Andrej Babis", "Politici", DATA / "obama.jpg", DATA / "biden.jpg")      # omyl: Bidenova tvář u Babiše
    _sync()
    _prepni("lukas", "eva")
    _sync()
    assert len(S.fotky_osoby("Andrej Babis")) == 2
    _prepni("eva", "lukas")
    from popisky.sdileni import _dhash_souboru
    f = next(p for p in S._slozka_osoby("Andrej Babis").iterdir() if p.name.startswith("1"))
    O.zaznamenej("smazat_tvar", {"jmeno": "Andrej Babis", "dhash": format(_dhash_souboru(f), "x")})
    S.smaz_fotku("Andrej Babis", f.name)
    _sync()
    _prepni("lukas", "eva")
    _sync(); _sync()
    assert len(S.fotky_osoby("Andrej Babis")) == 1


def test_nesdilene_osoby_se_neodeslou(svet):
    from popisky import synchronizace as Y2
    S.vytvor_klub("HC Vítkovice Ridera")
    S.uloz_osobu(None, {"jmeno": "Jan Tajný", "skupina": "Hokej", "klub": "HC Vítkovice Ridera", "cislo": "17"})
    S.uloz_osobu(None, {"jmeno": "Petr Veřejný", "skupina": "Hokej", "klub": "HC Vítkovice Ridera", "cislo": "9"})
    Y2.nastav_nesdilet(["Joe Biden", "jan tajný"])
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(svet.pem, "Lukáš"))
    assert Y2.je_nesdileny("JOE  BIDEN")
    # přejmenování nesdílené osoby se nikomu neoznámí (ani její jméno)
    S.uloz_osobu("Joe Biden", {"jmeno": "Joseph Biden"}, cast=["jmeno"])
    Y2.prejmenuj_v_nesdilenych("Joe Biden", "Joseph Biden")
    assert O.zaznamenej("prejmenovat", {"z": "Joe Biden", "na": "Joseph Biden"}) is None
    _sync()
    z, _i = svet.stahni_zip("Lukáš Kaboň")
    obsah = " ".join(z.namelist()) + z.read("soupisky/HC Vítkovice Ridera.csv").decode()
    assert "Biden" not in obsah and "Tajný" not in obsah and "Petr Veřejný" in obsah and "Andrej Babis" in obsah
    assert not any(k.startswith("opravy/") for k in svet.soubory())
    _prepni("lukas", "eva")
    _sync()
    assert "Joseph Biden" not in _lide() and "Jan Tajný" not in _lide() and "Petr Veřejný" in _lide()
    # zrušení nesdílení = osoba se při další synchronizaci odešle
    _prepni("eva", "lukas")
    assert Y2.mam_zmeny() is False
    Y2.nastav_nesdilet([])
    assert Y2.mam_zmeny()


def test_znovu_zalozena_smazana_osoba(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš"))
    _sync()
    _prepni("lukas", "eva"); _sync()
    assert "Joe Biden" in _lide()
    _prepni("eva", "lukas")
    S.smaz_osoby(["Joe Biden"]); O.zaznamenej("smazat_osobu", {"jmeno": "Joe Biden"}); _sync()
    _prepni("lukas", "eva"); _sync(); _sync()
    assert "Joe Biden" not in _lide()
    # Eva ho za měsíc vyfotí a založí znovu (smazání byl omyl / nový člověk se stejným jménem)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    _sync()
    _prepni("eva", "lukas"); _sync(); _sync()
    navrhy = list(Y.nacti_stav().get("navrhy", {}).values())
    assert [n["typ"] for n in navrhy] == ["zrusit"]            # Eva není správce -> návrh na zrušení smazání
    O.schval_navrh(navrhy[0]); _sync(); _sync()
    assert "Joe Biden" in _lide()
    _prepni("lukas", "petr"); _sync(); _sync()
    assert "Joe Biden" in _lide()

def test_popis_zruseni():
    O._uloz({"opravy": {"a1": {"id": "a1", "typ": "smazat_osobu", "data": {"jmeno": "Joe Biden"}}}})
    assert O.popis({"typ": "zrusit", "data": {"id": "a1"}}) == "vrácení opravy: smazání osoby Joe Biden"
