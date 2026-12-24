"""Audit 3 E: Přidělit jedinečná písmena (2.8.5) – návrh, uložení naráz, kódy trenérů, soubory pro PM, kolegové."""
import json, shutil
from conftest import N, DATA, osoba
from popisky import pm, sporty, kody


def _kluby(kluby, sport=None, zk=None, hrac="Jan Hrac"):
    for k in kluby:
        (N.SOUPISKY / f"{k}.csv").write_text(f"7;{hrac}\n", encoding="utf-8")
    sporty.uloz_kluby(sport or {})
    pm.uloz_zkratky(zk or {})


def _nove(pevne=None):
    return {r["klub"]: r for r in pm.navrh_zkratek(pevne)}


def test_sport_odhadnuty_z_hracu_jako_v_souborech_pm():
    """Klub bez nastaveného sportu, jehož hráči jsou ve skupině Fotbal, má v souborech pro PM (obnov_cr) i v Databázi
    sport Fotbal – návrh ho musí brát stejně (jinak ho bere jako „bez sportu“ a zbytečně mu bere písmena všech sportů)."""
    (N.SOUPISKY / "Odhad FK.csv").write_text("7;Karel Odhadnuty\n", encoding="utf-8")
    osoba("Karel Odhadnuty", "Fotbal", DATA / "obama.jpg")
    _kluby(["FC Baník Ostrava"], {"FC Baník Ostrava": "Fotbal"})
    r = _nove()
    assert r["Odhad FK"]["sport"] == "Fotbal"


def test_velikost_pismen_soucasne_zkratky_zustane():
    """Současné „t“ se nesmí měnit na „T“ – kódy v PM (=t7=) by se zbytečně změnily a kolegům by šla oprava."""
    _kluby(["FK Teplice", "FC Zlín"], {"FK Teplice": "Fotbal", "FC Zlín": "Fotbal"}, {"FK Teplice": "t"})
    r = _nove()
    assert r["FK Teplice"]["nove"] == "t"
    assert r["FC Zlín"]["nove"].upper() != "T"


def test_strety_pevnych_jsou_oznacene():
    _kluby(["HC A", "HC B", "HC C", "Bez Sportu", "FC D"], {"HC A": "Hokej", "HC B": "Hokej", "HC C": "Hokej", "FC D": "Fotbal"})
    r = _nove({"HC A": "X", "HC B": "x", "Bez Sportu": "D", "FC D": "D"})
    assert r["HC A"]["nove"] == "X" and r["HC B"]["nove"] == "X"          # zadané uživatelem zůstanou
    assert r["HC A"].get("stret") and r["HC B"].get("stret")
    assert r["Bez Sportu"].get("stret") and r["FC D"].get("stret")         # klub bez sportu se plete se všemi
    assert not r["HC C"].get("stret")


def test_navrh_serazeny_po_sportech():
    """Okno kreslí nadpis sportu při každé změně sportu – návrh musí jít po sportech, jinak se nadpisy opakují."""
    _kluby(["A Fotbal", "B Hokej", "C Fotbal", "D Hokej", "E nic"], {"A Fotbal": "Fotbal", "C Fotbal": "Fotbal",
                                                                     "B Hokej": "Hokej", "D Hokej": "Hokej"})
    sp = [r["sport"] for r in pm.navrh_zkratek()]
    bloky = [s for i, s in enumerate(sp) if i == 0 or sp[i - 1] != s]
    assert len(bloky) == len(set(bloky)) == 3 and bloky[-1] == ""


def test_dve_pismena_bez_zdvojeni_a_jedinecna():
    ks = [f"Klub {c}" for c in "ABCDEFGHJKLMNPRSTUVWXYZ"]
    _kluby(ks + ["Zlin Bez"], {k: "Fotbal" for k in ks})
    r = _nove()
    assert r["Zlin Bez"]["nove"] == "ZB"
    vse = [x["nove"].upper() for x in r.values()]
    assert len(set(vse)) == len(vse)


def test_mnoho_klubu_deterministicke_a_jedinecne():
    ks = [f"FC Klub {i:02d}" for i in range(60)]
    _kluby(ks + ["HC", "1", "Ščř Ž"], {**{k: "Fotbal" for k in ks[:40]}, **{k: "Hokej" for k in ks[40:]}})
    a, b = pm.navrh_zkratek(), pm.navrh_zkratek()
    assert a == b
    for sp in ("Fotbal", "Hokej"):
        z = [x["nove"].upper() for x in a if x["sport"] in (sp, "")]
        assert len(set(z)) == len(z)
    assert all(x["nove"] and x["nove"].isalpha() for x in a)


def test_nula_klubu():
    assert pm.navrh_zkratek() == []


def test_hromadne_trenari_a_soubory_pm():
    """Hromadná změna jde stejnou cestou jako op zkratka_klubu: kód trenéra (bez čísla) sleduje zkratku
    a soubory v export/Code replacements mají nová písmena."""
    from popisky import server
    from test_zz_audit2_d_prejmenovani import _api
    _kluby(["FC Baník Ostrava", "FK Teplice"], {"FC Baník Ostrava": "Fotbal", "FK Teplice": "Fotbal"},
           {"FC Baník Ostrava": "OVA", "FK Teplice": "V"})
    kody.uloz({"FC Baník Ostrava": {"osoby": [{"kod": "OVAT", "pred": "OVA", "cislo": "", "jmeno": "Pavel Trener",
                                               "post": "trenér", "pm": "Pavel Trener (trenér)"}]}})
    srv, port = server.spust_server(0)
    try:
        navrh = _api(port, "/api/sprava", {"op": "zkratky_navrh", "pevne": {"FC Baník Ostrava": "V"}})["navrh"]
        nove = {x["klub"]: x["nove"] for x in navrh}
        assert nove["FC Baník Ostrava"] == "V" and nove["FK Teplice"] != "V"
        r = _api(port, "/api/sprava", {"op": "zkratky_hromadne", "zkratky": nove})
        assert r["zmeneno"] == 2
        tr = kody.kody_klubu("FC Baník Ostrava")["osoby"][0]
        assert tr["kod"] == "VT"
        soubory = pm.obnov_cr()
        txt = next(f for f in soubory if f.name.startswith("Fotbal")).read_text(encoding="utf-8")
        assert "V7\tJan Hrac\tFC Baník Ostrava" in txt and "VT\tPavel Trener" in txt
        assert f"{nove['FK Teplice']}7\tJan Hrac\tFK Teplice" in txt
        assert "stejný kód" not in txt
    finally:
        srv.shutdown()
