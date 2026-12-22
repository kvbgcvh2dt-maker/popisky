"""Review B6 (c1) – sdílení: konvergence jen převzatých / souběžně přejmenovaných osob, samooprava bez zbytečného
stahování a bez přepisu při výpadku, zrušení z mých návrhů, pořadí oprav ve stejné vteřině, období správců,
obrázkové bomby od kolegů, přestupy, přepnutí repozitáře, ztracené návrhy."""
import base64, json, time, zipfile
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conftest import N, DATA, osoba
from popisky import synchronizace as Y, opravy as O, spravci as SP
from popisky.databaze import Databaze
from test_26_spravci_opravy import svet, _sync, _prepni, _lide  # noqa: F401


def _uloz_opravy(*opravy):
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["opravy"] = {o["id"]: o for o in opravy}
        Y._uloz_stav(s)


def _pub(k):
    return base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def test_konvergence_neslouci_nove_zalozenou_osobu():
    """Správce kdysi přejmenoval „Petr Novák“ → „Petr Novák (hokej)“ (rozlišení dvou lidí). Fotograf pak založí
    NOVOU osobu „Petr Novák“ (fotbalista). konvergence() (volá se po každém stažení dat kolegů / nové opravě /
    ručním importu) ji nevratně SLOUČÍ do hokejisty."""
    osoba("Petr Novák (hokej)", "Hokej", DATA / "obama.jpg")
    _uloz_opravy({"id": "a1", "typ": "prejmenovat", "data": {"z": "Petr Novák", "na": "Petr Novák (hokej)"},
                  "kdo": "spravce", "kdy": "2026-01-01T10:00:00"})
    osoba("Petr Novák", "Fotbal", DATA / "biden.jpg")          # nový, jiný člověk
    assert {"petr novák", "petr novák (hokej)"} <= set(Databaze().osoby)
    zmeny = O.konvergence()
    lide = set(Databaze().osoby)
    assert "petr novák" in lide, f"nová osoba byla sloučena: {zmeny}, zbývá {sorted(lide)}"


def test_samooprava_po_aktualizaci_stahuje_jen_par_souboru():
    """_samooprava: po přechodu z 2.5.5 (žádné overene_soubory) se pro KAŽDÝ známý přestup a opravu stáhne blob
    z GitHubu (_MALE_BLOBY je jen v paměti) – u tisíců přestupů = tisíce API požadavků v jedné synchronizaci."""
    prestupy = {}
    for i in range(1500):
        d = {"id": f"{i:016x}", "jmeno": f"Hráč {i}", "z": "A", "do": "B", "cislo": "", "sport": "", "kdo": "x",
             "kdy": "2026-01-01T10:00:00"}
        prestupy[d["id"]] = d
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["prestupy"] = prestupy
        Y._uloz_stav(s)
    from popisky import prestupy as PR
    soubory = {PR.cesta(d): {"sha": "s" + d["id"], "size": 200} for d in prestupy.values()}
    volani = []

    def maly_json(e):
        volani.append(e["sha"])
        return prestupy[e["sha"][1:]]
    Y._samooprava(soubory, maly_json)
    assert len(volani) < 100, f"první synchronizace po aktualizaci: {len(volani)} stažení blobů"


def test_vraceni_vycisteni_ma_vlastni_text():
    """vrat() u „vycistit_naucene“ hlásí text o sloučení."""
    from popisky import spravci as SP
    import pytest
    _uloz_opravy({"id": "v1", "typ": "vycistit_naucene", "data": {"jmeno": "X", "dhashe": []}, "kdo": "s",
                  "kdy": "2026-01-01T10:00:00"})
    with pytest.raises(SP.ChybaSpravcu) as e:
        O.vrat("v1")
    assert "Sloučení" not in str(e.value), str(e.value)


def test_samooprava_pri_vypadku_site_nic_neprepise():
    """Když stažení blobu selže (limit GitHub API, výpadek), samooprava soubor považuje za přepsaný a zařadí ho
    k NOVÉMU nahrání – při výpadku tak přepíše v repozitáři všechny přestupy/opravy svými kopiemi."""
    prestupy = {}
    for i in range(300):
        d = {"id": f"{i:016x}", "jmeno": f"Hráč {i}", "z": "A", "do": "B", "cislo": "", "sport": "", "kdo": "x",
             "kdy": "2026-01-01T10:00:00"}
        prestupy[d["id"]] = d
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["prestupy"] = prestupy
        s["k_odeslani"] = {}
        Y._uloz_stav(s)
    from popisky import prestupy as PR
    soubory = {PR.cesta(d): {"sha": "s" + d["id"], "size": 200} for d in prestupy.values()}

    def maly_json(e):
        raise Y.ChybaSynchronizace("API rate limit exceeded")
    n = Y._samooprava(soubory, maly_json)
    assert n == 0, f"při výpadku sítě zařazeno k přepsání {n} souborů"


def test_limit_naucenych_s_prevzatymi_bez_opakovaneho_prepoctu():
    """Vlastní + převzaté výřezy nad MAX_NAUCENYCH: _prepocitej_naucene vezme jen `limit` otisků, ale soubory
    nesmaže (převzaté se nemažou, vlastních není víc než limit) → srovnej_naucene() při KAŽDÉM startu najde
    nesoulad počtu výřezů a otisků a osobu přepočítá znovu (a znovu…)."""
    import numpy as np, cv2
    from popisky import sprava as S
    from popisky.databaze import uloz_vyrez, slozka_vyrezu
    N.nastav_hodnotu("MAX_NAUCENYCH", 4)
    k = "barack obama"
    img = cv2.imread(str(DATA / "obama.jpg"))
    rng = np.random.default_rng(1)
    soubory = []
    for i in range(6):
        v = cv2.resize(img, (112, 112))
        v = np.clip(v.astype(int) + rng.integers(-20, 20, v.shape), 0, 255).astype(np.uint8)
        soubory.append(uloz_vyrez(k, "plus", v))
    cizi = [str(p.relative_to(N.DATABAZE)) for p in soubory[:3]]       # 3 převzaté od kolegů, 3 vlastní
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav(); s["cizi"] = cizi; Y._uloz_stav(s)
    S._prepocitej_naucene(k)
    assert len(list((slozka_vyrezu(k) / "plus").glob("*.jpg"))) == 6
    assert S.srovnej_naucene() == [], "po přepočtu stále nesoulad → přepočet při každém startu"


def test_znovu_pridany_spravce_drivejsi_opravy_plati(monkeypatch):
    root, petr = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: _pub(root))
    SP.LOKALNI.unlink(missing_ok=True)
    e = {"jmeno": "Petr", "klic": _pub(petr), "hlavni": False, "pridan": "2026-01-01T00:00:00"}
    v1 = SP.podepis({"verze": 1, "spravci": [SP._s_certifikatem(e, root)], "byvali": [], "kdy": "x"}, root)
    assert SP.prijmi(v1)
    oprava = SP.podepis({"id": "o1", "typ": "smazat_osobu", "data": {"jmeno": "X"}, "kdo": "Petr",
                         "kdy": "2026-02-01T10:00:00"}, petr)
    assert SP.klic_plati(oprava["klic"], oprava["kdy"])
    v2 = SP.podepis({"verze": 2, "spravci": [], "kdy": "x",
                     "byvali": [dict(jmeno="Petr", klic=_pub(petr), pridan="2026-01-01T00:00:00", odebran="2026-03-01T00:00:00")]}, root)
    assert SP.prijmi(v2)
    assert SP.klic_plati(oprava["klic"], oprava["kdy"])          # dřívější oprava odebraného platí
    e3 = dict(e, pridan="2026-06-01T00:00:00")
    v3 = SP.podepis({"verze": 3, "spravci": [SP._s_certifikatem(e3, root)], "byvali": [], "kdy": "x"}, root)
    assert SP.prijmi(v3)
    assert SP.klic_plati(oprava["klic"], oprava["kdy"]), "po znovupřidání je jeho oprava z prvního období neplatná"


def test_prikaz_znovu_opravy_respektuje_muj_navrh_zrusit(monkeypatch):
    """Kolega (ne správce) osobu smazanou správcem založil znovu → znovu_zalozene() pošle NÁVRH „zrusit“
    (moje_navrhy). filtr() ho respektuje, ale příkaz „znovu_opravy“ (doktor.proved_prikaz) bere zrušení jen
    z s["opravy"] → osobu smaže znovu."""
    from conftest import DATA, osoba
    from popisky import synchronizace as Y, doktor as DK
    from popisky.databaze import Databaze
    root = Ed25519PrivateKey.generate()
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: _pub(root))
    o = SP.podepis({"id": "s1", "typ": "smazat_osobu", "data": {"jmeno": "Joe Biden"}, "kdo": "spravce",
                    "kdy": "2026-01-01T10:00:00"}, root)
    navrh = {"id": "n1", "typ": "zrusit", "data": {"id": "s1"}, "kdo": "ja", "kdy": "2026-02-01T10:00:00"}
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["opravy"] = {"s1": o}
        s["moje_navrhy"] = {"n1": navrh}
        Y._uloz_stav(s)
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    prevod, _z = __import__("popisky.opravy", fromlist=["filtr"]).filtr()
    assert prevod("Joe Biden") == "Joe Biden"                   # filtr: smazání je (mým návrhem) zrušené
    DK.proved_prikaz("znovu_opravy")
    assert "joe biden" in Databaze().osoby, "příkaz správce osobu smazal znovu"


def test_prejmenovani_pred_upravou_ve_stejne_sekunde(monkeypatch):
    """Uložení osoby se změnou jména i strany vytvoří „prejmenovat“ a „upravit“ (na NOVÉ jméno) se stejným kdy.
    Kolegové řadí podle (kdy, id) – id je náhodné, takže v ~50 % se úprava provede dřív než přejmenování
    (osoba s novým jménem ještě není) a ztratí se."""
    from conftest import DATA, osoba
    from popisky import opravy as O
    from popisky.databaze import cti_info
    from popisky import sprava as S
    root = Ed25519PrivateKey.generate()
    monkeypatch.setattr(SP, "hlavni_verejny", lambda: _pub(root))
    osoba("Andrej Babis", "Politici", DATA / "obama.jpg")
    kdy = "2026-05-01T10:00:00"
    prej = SP.podepis({"id": "ffffffff00000001", "typ": "prejmenovat", "data": {"z": "Andrej Babis", "na": "Andrej Babiš"},
                       "kdo": "s", "kdy": kdy}, root)
    upr = SP.podepis({"id": "0000000000000002", "typ": "upravit",
                      "data": {"jmeno": "Andrej Babiš", "zmeny": {"strana": "ANO"}}, "kdo": "s", "kdy": kdy}, root)
    O.zpracuj_z_repa([prej, upr])
    sl = S._slozka_osoby("Andrej Babiš")
    assert sl, "přejmenování neproběhlo"
    assert cti_info(sl).get("strana") == "ANO", "úprava strany se ztratila (provedena před přejmenováním)"


def test_konvergence_sjednoti_osobu_jen_z_dat_kolegu():
    """Osoba pod starým jménem, jejíž všechny fotky přišly od kolegů, se sjednotí; vlastní zůstane."""
    _uloz_opravy({"id": "a1", "typ": "prejmenovat", "data": {"z": "Jan Stary", "na": "Jan Novy"},
                  "kdo": "spravce", "kdy": "2026-01-01T10:00:00"})
    d = osoba("Jan Stary", "Politici", DATA / "obama.jpg")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav(); s["cizi"] = [str(f.relative_to(N.DATABAZE)) for f in d.iterdir() if f.suffix == ".jpg"]
        Y._uloz_stav(s)
    O.konvergence()
    lide = set(Databaze().osoby)
    assert "jan novy" in lide and "jan stary" not in lide


def test_obrazkova_bomba_od_kolegy_se_nedekoduje(tmp_path):
    from popisky.sdileni import sloucit, FORMAT, VERZE, _model_id, _dhash_bajtu, _bezpecna_fotka
    # PNG hlavička s rozměry 60000×60000 (dekódování by zabralo GB paměti)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (60000).to_bytes(4, "big") * 2 + b"\x08\x02\x00\x00\x00" + b"\x00" * 64
    assert _dhash_bajtu(png) is None and _bezpecna_fotka(png) is None
    assert _dhash_bajtu(b"GIF89a" + b"\x00" * 100) is None                   # neznámý formát = odmítnout
    b = tmp_path / "bomba.zip"
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": FORMAT, "verze": VERZE, "model": _model_id()}))
        z.writestr("tvare/Politici/Bomba/0.jpg", png)
        z.writestr("vyrezy/Bomba/plus/0123456789abcdef.jpg", png)
    r = sloucit(b, provest=True)
    assert r["nove_fotky"] == 0 and r["vyrezy"] == 0


def test_pozdejsi_prestup_kolegy_prebije_vraceni_spravcem(svet):
    from popisky import prestupy as PR, sprava as S
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(svet.pem, "Lukáš"))
    S.vytvor_klub("HC Domácí"); S.vytvor_klub("HC Hosté")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    pred = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 3600))
    PR.prijmi([{"id": "abcdef0123456781", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "kdo": "Eva", "kdy": pred}])
    PR.proved_vse()
    PR.vrat("abcdef0123456781")                                   # správce vrátí (podepsané, teď)
    PR.proved_vse()
    kluby = lambda: set(PR._kluby_osoby("Jan Novák")[0]) | set(PR._kluby_osoby("Jan Novák")[1])
    assert kluby() == {"HC Domácí"}
    ted = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 5))   # o chvíli později (hodiny kolegy)
    PR.prijmi([{"id": "abcdef0123456782", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "kdo": "Eva", "kdy": ted}])
    PR.proved_vse()
    assert kluby() == {"HC Hosté"}, "pozdější skutečný přestup kolegy (ze stejného dne) má platit"


def test_seznam_spravcu_se_nenahraje_do_jineho_repozitare(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš")); _sync()
    assert SP.seznam()["verze"] == 1
    with Y.STAV_ZAMEK:                                            # jako by šlo o jiný (dřívější) repozitář
        s = Y.nacti_stav(); s["repo"] = "nekdo/jiny"; Y._uloz_stav(s)
    soubory = dict(g.soubory()); soubory.pop(SP.SOUBOR_REPO); g.hlava = g._commit(g._strom(soubory), [])
    _sync()
    assert SP.SOUBOR_REPO not in g.soubory(), "seznam z jiného repozitáře se nesmí nahrát"
    assert SP.seznam()["verze"] == 0


def test_ztraceny_navrh_se_posle_znovu_nejvys_jednou(svet):
    g = svet
    O.do_fronty(SP.SOUBOR_REPO, SP.zalozit_hlavniho(g.pem, "Lukáš")); _sync()
    _prepni("lukas", "petr"); _sync()
    from popisky import sprava as S
    S.uloz_osobu("Andrej Babis", {"jmeno": "Andrej Babiš"}, cast=["jmeno"])
    assert O.zaznamenej("prejmenovat", {"z": "Andrej Babis", "na": "Andrej Babiš"}) == "navrh"
    _sync()
    for kolo in range(2):                                         # správce se starší verzí návrh smaže (bez vyrizene/)
        s = {k: v for k, v in g.soubory().items() if not k.startswith("navrhy/")}
        g.hlava = g._commit(g._strom(s), [])
        _sync()
    assert not any(k.startswith("navrhy/") for k in g.soubory()) and Y.nacti_stav().get("moje_navrhy") == {}
