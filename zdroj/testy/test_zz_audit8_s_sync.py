"""Audit 8 S (24. 12. 2026): odolnost synchronizace se sdíleným repozitářem – posunuté hodiny, omezení GitHubu
v každém jazyce, spojení přerušené uprostřed, poškozený stav synchronizace, dva běhy (dva procesy) naráz."""
import http.client, json, time
import pytest
from conftest import N, osoba, DATA
from popisky import synchronizace as Y, i18n
from test_19_synchronizace import FalesnyGitHub, gh  # noqa: F401  (fixture)


@pytest.fixture
def nastaveno(gh):
    N.nastav_hodnotu("SDILENI_JMENO", "Fotograf A")
    return gh


def test_posunute_hodiny_nezastavi_synchronizaci(nastaveno):
    """Hodiny Macu byly chvíli o rok napřed (baterie, ruční nastavení) a pak se vrátily: čas posledního pokusu
    / nahrání / pauzy je „v budoucnu“. Synchronizace se nesmí zastavit až do té doby."""
    za_rok = time.time() + 365 * 86400
    st = Y.nacti_stav()
    st.update(posledni_pokus=za_rok, posledni_nahrani=za_rok, pauza_do=za_rok)
    Y._uloz_stav(st)
    assert not Y.v_pauze()
    assert Y.je_cas()
    assert Y.lze_nahrat_zmenu()
    st["posledni_pokus"] = "nesmysl"                    # ručně poškozená hodnota nesmí shodit smyčku
    Y._uloz_stav(st)
    assert Y.je_cas()


@pytest.mark.parametrize("jazyk", ["sk", "hu"])
def test_omezeni_githubu_da_pauzu_v_kazdem_jazyce(nastaveno, monkeypatch, jazyk):
    """403 „rate limit“ → pauza 20 minut. Dřív se poznalo jen podle českého / anglického textu hlášky."""
    i18n.nastav_jazyk(jazyk)

    def omezeno(*_a, **_k):
        raise Y._chyba_http(403, b'{"message": "API rate limit exceeded for user"}')
    monkeypatch.setattr(Y, "_pozadavek", omezeno)
    with pytest.raises(Y.ChybaSynchronizace):
        Y.synchronizovat(lambda *_: None)
    assert Y.v_pauze()


def test_429_je_take_omezeni(nastaveno, monkeypatch):
    def omezeno(*_a, **_k):
        raise Y._chyba_http(429, b"Too Many Requests")
    monkeypatch.setattr(Y, "_pozadavek", omezeno)
    with pytest.raises(Y.ChybaSynchronizace):
        Y.synchronizovat(lambda *_: None)
    assert Y.v_pauze()


class _Odpoved:
    def __init__(self, data=None, chyba=None):
        self.data, self.chyba = data, chyba

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, *_a):
        if self.chyba:
            raise self.chyba
        return self.data


@pytest.mark.parametrize("odpoved", [_Odpoved(chyba=http.client.IncompleteRead(b"abc", 1000)),
                                     _Odpoved(chyba=http.client.RemoteDisconnected("spojení ukončeno")),
                                     _Odpoved(data=b"<html>502 Bad Gateway</html>")])
def test_prerusene_spojeni_je_srozumitelna_chyba(monkeypatch, odpoved):
    """Wi-Fi vypadne uprostřed stahování části databáze (nebo se Mac uspí), proxy vrátí HTML místo JSON:
    musí to být běžná chyba synchronizace (uloží se, zkusí se později), ne pád vlákna s technickým textem."""
    from popisky import sit
    Y.uloz_klic("github_pat_TESTOVACI_KLIC_1234567890")
    monkeypatch.setattr(sit, "otevri", lambda *a, **k: odpoved)
    with pytest.raises(Y.ChybaSynchronizace):
        Y._pozadavek("GET", "/repos/kolegove/popisky-databaze")
    N.nastav_hodnotu("SDILENI_REPO", "kolegove/popisky-databaze")
    N.nastav_hodnotu("SDILENI_JMENO", "Fotograf A")
    assert Y.automaticky(vynutit=True) is None          # automatika chybu jen zapíše
    assert "GitHub" in Y.nacti_stav().get("chyba", "")
    Y.uloz_klic("")


def test_poskozeny_stav_synchronizace_se_neztrati(nastaveno):
    """sdileni.json uříznutý (výpadek proudu) nebo jiného typu: nesmí shodit okno ani synchronizaci a fronta
    neodeslaných oprav i evidence převzatých fotek se nesmí ztratit (převzaté by se nahrály jako moje)."""
    Y._uloz_stav({"k_odeslani": {"opravy/2026-a.json": "{}"}, "cizi": ["tvare/Politici/X/0.jpg"], "repo": "kolegove/popisky-databaze"})
    puvodni = Y.STAV.read_bytes()
    Y.STAV.write_bytes(puvodni[:25])
    s = Y.nacti_stav()
    assert s.get("k_odeslani") == {"opravy/2026-a.json": "{}"} and s.get("cizi") == ["tvare/Politici/X/0.jpg"]
    assert Y.STAV.with_name(Y.STAV.name + ".poskozeny").read_bytes() == puvodni[:25]
    for vadny in (b"[1, 2]", b"null"):
        Y.STAV.write_bytes(vadny)
        assert isinstance(Y.nacti_stav(), dict)
        Y.v_pauze(); Y.je_cas(); Y.lze_nahrat_zmenu()
    Y.STAV.write_bytes(b"[1, 2]")
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    r = Y.synchronizovat(lambda *_: None)                 # synchronizace s poškozeným stavem proběhne
    assert r["nahrano"]


def test_druhy_proces_nesynchronizuje_soucasne(nastaveno):
    """Popisky otevřené dvakrát (aplikace + „Spustit v prohlížeči“): dvě sloučení dat kolegů naráz by zdvojila
    fotky. Druhý proces synchronizaci nespustí (zámek souboru, systém ho po pádu uvolní sám)."""
    import fcntl, subprocess, sys
    Y.ZAMEK_SOUBOR.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([sys.executable, "-c", "import fcntl,sys,time; f=open(sys.argv[1],'a'); "
                          "fcntl.flock(f, fcntl.LOCK_EX); print('ok', flush=True); time.sleep(30)", str(Y.ZAMEK_SOUBOR)],
                         stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "ok"
        n = len(nastaveno.pozadavky)
        with pytest.raises(Y.ChybaSynchronizace):
            Y.synchronizovat(lambda *_: None)
        assert len(nastaveno.pozadavky) == n               # na GitHub ani nesáhl
    finally:
        p.kill(); p.wait()
    osoba("Barack Obama", "Politici", DATA / "obama.jpg")
    assert Y.synchronizovat(lambda *_: None)["nahrano"]   # po skončení (i pádu) druhého procesu zámek nedrží nikdo


from test_19_synchronizace import dva, _prepni, _osoby  # noqa: F401,E402  (fixture)


def test_vadna_data_jednoho_kolegy_nezastavi_synchronizaci(dva, monkeypatch):
    """Sloučení dat jednoho kolegy spadne jinou chybou než ChybaSdileni (poškozená fotka v balíčku, jiný formát):
    dřív se zastavila celá synchronizace – natrvalo a u všech (ani vlastní data se nenahrála). Co se stihlo
    sloučit, je převzaté (nenahraje se zpět jako moje) a vadná data se nestahují znovu každých 15 minut."""
    from popisky import sdileni as SD
    Y.synchronizovat(lambda *_: None)                    # Lukáš nahraje
    _prepni("lukas", "petr")
    puvodni = SD.sloucit
    rozdelane = N.TVARE / "Politici" / "Barack Obama"

    def vadne(*a, **k):
        rozdelane.mkdir(parents=True, exist_ok=True)
        (rozdelane / "0.jpg").write_bytes((DATA / "obama.jpg").read_bytes())
        raise KeyError("neznámá položka")
    monkeypatch.setattr(SD, "sloucit", vadne)
    hl = []
    r = Y.synchronizovat(hl.append)
    assert r["nahrano"] and not r["stazeno_od"]          # svoje data Petr nahrál
    assert any("Lukáš Kaboň" in h and "přeskočeno" in h for h in hl)
    assert "tvare/Politici/Barack Obama/0.jpg" in Y._cizi()
    n = len([p for p in dva.pozadavky if "/git/blobs/" in p[1] and p[0] == "GET"])
    Y.synchronizovat(lambda *_: None)
    assert len([p for p in dva.pozadavky if "/git/blobs/" in p[1] and p[0] == "GET"]) == n   # znovu se nestahuje
    monkeypatch.setattr(SD, "sloucit", puvodni)
    monkeypatch.setattr(Y, "_verze", lambda: "99.0.0")   # po aktualizaci programu se to zkusí znovu
    r = Y.synchronizovat(lambda *_: None)
    assert r["stazeno_od"] == ["Lukáš Kaboň"]


def test_nesmyslna_velikost_casti_nezastavi_synchronizaci(dva):
    Y.synchronizovat(lambda *_: None)
    s = dva.soubory()
    info = json.loads(dva.bloby[s["clenove/Lukáš Kaboň/info.json"]])
    info["casti"][0]["velikost"] = "hodně"
    t = dict(s); t["clenove/Lukáš Kaboň/info.json"] = dva._blob(json.dumps(info).encode())
    dva.hlava = dva._commit(dva._strom(t), [])
    _prepni("lukas", "petr")
    hl = []
    r = Y.synchronizovat(hl.append)
    assert r["nahrano"] and any("poškozený záznam" in h for h in hl)


def test_automatika_neprepise_opravu_zarazenou_z_okna(nastaveno, monkeypatch):
    """Automatika zapisuje čas pokusu do stavu synchronizace. Bez zámku by starou kopií stavu přepsala opravu,
    kterou fotograf ve stejné chvíli zařadil k odeslání z okna – oprava by se ztratila."""
    import threading
    from popisky import opravy as O
    monkeypatch.setattr(Y, "synchronizovat", lambda *a, **k: {})
    puvodni = Y.nacti_stav
    vlakna = []

    def nacti():
        s = puvodni()
        if not vlakna and threading.current_thread() is threading.main_thread():
            t = threading.Thread(target=O.do_fronty, args=("opravy/2026-x.json", {"id": "x"}))   # „okno“
            vlakna.append(t)
            t.start()
            t.join(0.5)
        return s
    monkeypatch.setattr(Y, "nacti_stav", nacti)
    Y.automaticky(vynutit=True)
    vlakna[0].join(10)
    assert "opravy/2026-x.json" in puvodni().get("k_odeslani", {})


def test_mezipamet_malych_souboru_neroste_donekonecna(monkeypatch):
    """info.json kolegů (stovky kB) má po každém jejich nahrání nový sha – aplikace otevřená celý den by v paměti
    držela tisíce starých verzí (dřív limit jen 3000 kusů = klidně GB)."""
    Y._MALE_BLOBY.clear()
    monkeypatch.setattr(Y, "_blob", lambda repo, sha: b"x" * 500_000)
    for i in range(400):
        Y._maly_blob("a/b", f"{i:040d}")
    assert sum(len(v) for v in Y._MALE_BLOBY.values()) <= 64 * 1024 * 1024
    Y._MALE_BLOBY.clear()
