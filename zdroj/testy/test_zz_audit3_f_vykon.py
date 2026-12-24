"""Audit 3 F: výkon s velkým množstvím fotek (1500+) a osob (1300) – nic kvadratického v hlavní cestě."""
import json
from conftest import N
from popisky import kontrola as K


def test_obnov_vysledku_nacte_databazi_jednou(monkeypatch):
    """Přehled „Popsat fotky“ po přepočtu / otevření stránky: dřív se pro každou fotku načítala celá databáze
    (1500 × ~50 ms s 1300 osobami = přes minutu pod zámkem přehledu – stála i Kontrola)."""
    K.ZAZNAMY.mkdir(parents=True, exist_ok=True)
    vys = []
    for i in range(40):
        zid = f"a{i:04d}"
        (K.ZAZNAMY / f"{zid}.json").write_text(json.dumps({"akce": "x", "soubor": f"{i}.jpg", "subjekty": [
            {"x": 10, "b": [0.1, 0.1, 0.1, 0.1], "osoba": "jan novak", "hlavni": True}]}), encoding="utf-8")
        vys.append({"id": zid, "soubor": f"{i}.jpg"})
    pocet = [0]
    puv = K.Databaze

    def pocitej():
        pocet[0] += 1
        return puv()
    monkeypatch.setattr(K, "Databaze", pocitej)
    K.obnov_vysledky(vys)
    assert all(v.get("jmena") == ["jan novak"] for v in vys)
    assert pocet[0] <= 1, pocet[0]


def test_jmena_v_popisku_bez_opakovane_kompilace(monkeypatch):
    """Jména v popisku fotky (každá fotka při popisu i učení): vzor jména se pro každou z 1300 osob kompiloval
    při každé fotce znovu (cache modulu re má jen 512 míst) – ~70 ms na fotku navíc."""
    from popisky import kody
    from popisky.databaze import Databaze
    for i in range(60):
        d = N.TVARE / "Fotbal" / f"Hráč{i} Příjmení{i}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "0.jpg").write_bytes(b"x")
    db = Databaze()
    assert len(kody.najdi_v_textu("Na snímku Hráč5 Příjmení5.", db)) == 1
    volani = [0]
    puv = kody.re.compile

    def pocitej(*a, **k):
        volani[0] += 1
        return puv(*a, **k)
    monkeypatch.setattr(kody.re, "compile", pocitej)
    assert kody.najdi_v_textu("Na snímku Hráč7 Příjmení7.", db)
    assert volani[0] < 10, volani[0]
