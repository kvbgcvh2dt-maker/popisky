"""2.6.0 – nálezy nezávislé review: manifest bez sekvence, souběh mezipaměti Kontroly, „Popsat znovu“ rozpoznává
znovu, neúspěšný zápis kopie, limit naučených s převzatými výřezy, nedělitelná mezera ve formátu jména."""
import base64, json, threading
import numpy as np
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from conftest import N, DATA, osoba, akce, do_vstupu
from popisky import aktualizace as A


@pytest.fixture
def klic(tmp_path, monkeypatch):
    k = Ed25519PrivateKey.generate()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    (tmp_path / "pub").write_text(pub)
    monkeypatch.setattr(A, "KLIC", tmp_path / "pub")
    return k


def _podepis(m, k):
    m = dict(m)
    m["podpis"] = base64.b64encode(k.sign(A.kanonicky(m))).decode()
    return m


def test_manifest_bez_sekvence_obejde_ochranu_proti_vraceni(tmp_path, klic):
    """Starý (2.5.x) platně podepsaný manifest NEMÁ pole sekvence → kontrola isinstance(sek, int) ho propustí,
    i když klient už zná max_sekvence. Ochrana proti vrácení jde obejít přehráním libovolného staršího manifestu."""
    k = klic
    novy = _podepis({"format": A.FORMAT, "verze_formatu": 1, "vydano": "2026-12-20", "sekvence": 2000, "modely": []}, k)
    stary_bez_sekvence = _podepis({"format": A.FORMAT, "verze_formatu": 1, "vydano": "2020-01-01",
                                   "modely": [{"id": "stary-vadny", "typ": "tvare", "verze": "1", "url": "x.zip",
                                               "sha256": "0" * 64, "doporuceny": True}]}, k)
    (tmp_path / "n.json").write_text(json.dumps(novy)); (tmp_path / "s.json").write_text(json.dumps(stary_bez_sekvence))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(tmp_path / "n.json"))
    assert A.zkontroluj(vynutit=True).get("max_sekvence") == 2000
    N.nastav_hodnotu("AKTUALIZACE_URL", str(tmp_path / "s.json"))
    s = A.zkontroluj(vynutit=True)
    # správně: chyba a vydáno zůstane 2026-12-20
    assert s.get("chyba"), f"starší manifest bez sekvence přijat: vydano={s.get('vydano')} modely={s['nove'].get('modely')}"


def test_kontrola_cache_soubeh(monkeypatch):
    """_zaznamy_s_cache: úklid mezipaměti iteruje sdílený dict, zatímco jiné vlákno (ThreadingHTTPServer) do něj zapisuje."""
    from popisky import kontrola as K
    K.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    for i in range(3000):
        (K.ZAZNAMY / f"{i:06x}.json").write_text(json.dumps({"akce": "x", "i": i}))
    chyby = []

    def prace(n):
        for kolo in range(n):
            try:
                K._CACHE_SEZNAMU.clear() if kolo % 2 else None
                list(K._zaznamy_s_cache())
            except Exception as e:      # noqa: BLE001
                chyby.append(repr(e))
                return
    vl = [threading.Thread(target=prace, args=(15,)) for _ in range(4)]
    for v in vl: v.start()
    for v in vl: v.join()
    assert not chyby, chyby[:3]


@pytest.fixture
def lide():
    osoba("Barack Obama", "Politici", DATA / "obama.jpg", popis="prezident USA")
    osoba("Joe Biden", "Politici", DATA / "biden.jpg", popis="viceprezident")


def test_popsat_znovu_pouzije_stare_otisky_ze_zaznamu(lide):
    """prevzaty_rychle: záznam téže fotky bez ručního zásahu → „Popsat znovu“ (znovu=True) už nerozpoznává,
    porovná jen otisky ULOŽENÉ v záznamu. Záznamy z 2.5.5 mají otisky ze starého zarovnání (bez antialiasingu,
    bez druhého pohledu) a záznam nenese verzi zarovnání → nic to nepozná. Simulace: uložený otisk se „zestárne“
    (nahradí otiskem jiné osoby) – nové rozpoznání by dalo Obamu."""
    from popisky.zpracovani import Popisovac, emb_kod, ZAZNAMY
    from popisky.tvare import TvarovyModel
    import cv2
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        v = p.zpracuj(f)
    finally:
        p.zavri()
    assert v["jmena"] == ["Barack Obama"], v
    zp = sorted(ZAZNAMY.glob("*.json"), key=lambda x: x.stat().st_mtime)[-1]
    z = json.loads(zp.read_text())
    assert z.get("z") == 2                                 # záznam nese verzi zarovnání
    m = TvarovyModel()
    biden = m.najdi(cv2.imread(str(DATA / "biden.jpg"), cv2.IMREAD_REDUCED_COLOR_2))[0]["emb"]
    for s in z["subjekty"]:
        if s.get("e"):
            s["e"] = emb_kod(biden)
    zp.write_text(json.dumps(z))
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        v2 = p.zpracuj(f, znovu=True)
    finally:
        p.zavri()
    assert v2["jmena"] == ["Barack Obama"], f"Popsat znovu nerozpoznávalo znovu, převzalo uložené otisky: {v2['jmena']}"


def test_neuspesny_zapis_nechá_kopii_a_druhy_beh_ji_preskoci(lide, monkeypatch):
    """ChybaZapisu (karta zamčená, plný disk) po shutil.copy2 do hotovo: kopie bez popisku zůstane a další
    „Popsat fotky“ ji přeskočí jako hotovou (cil.exists() + stejný otisk souboru)."""
    from popisky import metadata as MD
    from popisky.zpracovani import Popisovac
    a = akce(popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", prepsat_popisek=True)
    f, = do_vstupu(DATA / "obama2.jpg")
    puv = MD.ExifTool.zapis

    def spatne(self, soubor, **kw):
        raise MD.ChybaZapisu("Do fotky se nepodařilo zapsat: test")
    monkeypatch.setattr(MD.ExifTool, "zapis", spatne)
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        with pytest.raises(MD.ChybaZapisu):
            p.zpracuj(f)
    finally:
        p.zavri()
    monkeypatch.setattr(MD.ExifTool, "zapis", puv)
    p = Popisovac(a, hlaseni=lambda *_: None)
    try:
        v = p.zpracuj(f)
    finally:
        p.zavri()
    assert v is not None and v.get("jmena") == ["Barack Obama"], f"druhý běh fotku přeskočil: {v}"


from popisky import synchronizace as Y  # noqa: E402


def test_limit_naucenych_s_prevzatymi_prepocet_pri_kazdem_startu():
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


def test_format_jmena_zachova_nedelitelnou_mezeru():
    """formatuj_jmeno: " ".join(...split()) proti ReDoS zahodí i NBSP (Option+mezera na Macu) – 2.5.5 ji zachovala."""
    from popisky.zpracovani import formatuj_jmeno

    class O:
        jmena = {}; strana = ""; klub = ""; cislo = ""
        def funkce(self, j): return "ministr"
    assert formatuj_jmeno("{popis}\u00a0{jmeno}", O(), "Jan Novák", "cs") == "ministr\u00a0Jan Novák"
