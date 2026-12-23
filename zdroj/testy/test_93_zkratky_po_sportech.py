"""2.7.11: stejné písmeno pro PM v různých sportech (hokej O, fotbal O) se nesplete: Kvalita ho nehlásí,
kódy v popisku platí jen pro sport / týmy akce a export všech klubů dá soubor pro každý sport."""
from conftest import N, akce
from popisky import pm, kvalita, kody, sporty as SPT
from popisky.databaze import Databaze


def _kluby():
    (N.SOUPISKY / "HC Olomouc.csv").write_text("17;Jan Hokejista\n", encoding="utf-8")
    (N.SOUPISKY / "SK Sigma Olomouc.csv").write_text("17;Petr Fotbalista\n", encoding="utf-8")
    (N.SOUPISKY / "HC Ostrava.csv").write_text("17;Karel Druhy\n", encoding="utf-8")
    for sk in ("Hokej", "Fotbal"):
        (N.TVARE / sk).mkdir(parents=True, exist_ok=True)
    from popisky import sprava as S
    S.nastav_sport_klubu("HC Olomouc", "Hokej"); S.nastav_sport_klubu("SK Sigma Olomouc", "Fotbal"); S.nastav_sport_klubu("HC Ostrava", "Hokej")
    z = pm.nacti_zkratky(); z.update({"HC Olomouc": "O", "SK Sigma Olomouc": "O", "HC Ostrava": "V"}); pm.uloz_zkratky(z)


def test_ruzne_sporty_stejne_pismeno():
    _kluby()
    assert not [x for x in kvalita.kontrola()["nalezy"] if x["typ"] in ("stejny_kod", "stejna_zkratka")]
    db = Databaze()
    # hokejová akce bez týmů → O17 je hokejista, ne fotbalista
    a = akce("Hokej", skupiny=["Hokej"])
    kl = kody.kluby_akce(a, db)
    assert "HC Olomouc" in kl and "SK Sigma Olomouc" not in kl
    assert kody.najdi_v_textu("Na snímku O17.", db, kl) == ["jan hokejista"]
    f = akce("Fotbal", skupiny=["Fotbal"])
    assert kody.najdi_v_textu("Na snímku O17.", db, kody.kluby_akce(f, db)) == ["petr fotbalista"]
    assert kody.najdi_v_textu("Na snímku O17.", db, None) == []          # bez sportu nejednoznačné → nic


def test_stejne_pismeno_v_jednom_sportu_hlasi_jednou():
    _kluby()
    z = pm.nacti_zkratky(); z["HC Ostrava"] = "O"; pm.uloz_zkratky(z)
    n = kvalita.kontrola()["nalezy"]
    zk = [x for x in n if x["typ"] == "stejna_zkratka"]
    assert len(zk) == 1 and zk[0]["jmeno"] == "HC Olomouc · HC Ostrava"
    assert not [x for x in n if x["typ"] == "stejny_kod"]                # vysvětleno zprávou o zkratce


def test_export_po_sportech(monkeypatch):
    _kluby()
    from popisky import server
    import json, urllib.request
    from conftest import hlavicky_aplikace
    monkeypatch.setattr(server, "_ukaz_soubor", lambda *a, **k: None)
    srv, port = server.spust_server(0)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/export_kody", json.dumps(
            {"kluby": [{"klub": "HC Olomouc", "zkratka": "O"}, {"klub": "SK Sigma Olomouc", "zkratka": "O"}, {"klub": "HC Ostrava", "zkratka": "V"}]}).encode(),
            hlavicky_aplikace())
        r = json.loads(urllib.request.urlopen(req).read())
    finally:
        srv.shutdown()
    assert sorted(r["soubory"]) == ["Fotbal – code replacements.txt", "Hokej – code replacements.txt"]
    hok = (pm.EXPORT / "Hokej – code replacements.txt").read_text(encoding="utf-8")
    assert "O17\tJan Hokejista" in hok and "Fotbalista" not in hok


def test_soubory_pro_pm_se_aktualizuji_samy():
    """Změna zkratky (V → VV) přepíše soubory pro PM v export/Code replacements sama – sport i klub."""
    _kluby()
    soubory = pm.obnov_cr()
    hok = pm.CR_SLOZKA / "Hokej – code replacements.txt"
    klub = pm.CR_SLOZKA / "Kluby" / "HC Ostrava – code replacements.txt"
    assert hok in soubory and klub in soubory and (pm.CR_SLOZKA / "Fotbal – code replacements.txt") in soubory
    assert "V17\tKarel Druhy" in klub.read_text(encoding="utf-8")
    z = pm.nacti_zkratky(); z["HC Ostrava"] = "VV"; pm.uloz_zkratky(z)
    pm.obnov_cr()
    assert "VV17\tKarel Druhy" in klub.read_text(encoding="utf-8") and "VV17\tKarel Druhy" in hok.read_text(encoding="utf-8")
    assert "\nV17\t" not in hok.read_text(encoding="utf-8")
    (N.SOUPISKY / "HC Ostrava.csv").unlink()                # smazaný klub → jeho soubor zmizí
    pm.obnov_cr()
    assert not klub.exists()


def test_aktualni_zapas_jen_tymy_akce():
    """„_Aktuální zápas“ = jen týmy naposledy uložené akce – v PM stačí zapnout tenhle jeden soubor."""
    _kluby()
    akce("Zapas", skupiny=["Hokej"], tymy=[("HC Olomouc", ""), ("HC Ostrava", "")])
    pm.obnov_cr()
    f = pm.CR_SLOZKA / f"{pm.AKTUALNI_ZAPAS} – code replacements.txt"
    t = f.read_text(encoding="utf-8")
    assert "O17\tJan Hokejista" in t and "V17\tKarel Druhy" in t and "Fotbalista" not in t
