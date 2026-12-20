"""2.0.1: zabezpečení nových částí – sporty, přestupy a hlášení od kolegů nesmí zapsat mimo databázi ani vynést klíč."""
import json
import zipfile
import pytest
from conftest import N
from popisky import sprava as S, sporty as SP, prestupy as PR, hlaseni as HL, diagnostika as DG
from test_19_synchronizace import gh, dva, _prepni, SKLAD  # noqa: F401


def test_zlomyslny_sport_od_kolegy_nezapise_mimo_databazi(tmp_path):
    S.vytvor_klub("HC Domácí")
    SP.dopln({"HC Domácí": "../../../../tmp/utok", "../x": "Hokej"}, {"../../y": "tym"})
    assert all("/" not in v and not v.startswith(".") for v in SP.nacti_kluby().values())
    assert all("/" not in k and not k.startswith(".") for k in SP.nacti_kluby())
    # i kdyby soubor někdo podvrhl přímo na disku
    SP.SOUBOR_KLUBY.write_text(json.dumps({"HC Domácí": "../../../utok"}), encoding="utf-8")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "", "klub": "HC Domácí", "cislo": "17"})
    o = next(x for x in S.prehled()["osoby"] if x["jmeno"] == "Jan Novák")
    assert "/" not in o["skupina"] and not o["skupina"].startswith(".")
    assert not (N.KOREN.parent / "utok").exists() and not (N.DATABAZE / "utok").exists()
    for p in N.TVARE.rglob("*"):
        assert N.TVARE.resolve() in p.resolve().parents


def test_zlomyslny_prestup_se_zahodi_a_klub_je_bezpecny():
    zle = [{"id": "abcdef1234567890", "jmeno": "Jan", "z": "A", "do": "B", "kdy": "../../../../x"},
           {"id": "abcdef1234567891", "jmeno": "Jan", "z": "A", "do": "B", "kdy": "2026-12-20T10:00:00", "cislo": "1;rm"},
           {"id": "abcdef1234567892", "jmeno": "x" * 500, "z": "A", "do": "B", "kdy": "2026-12-20T10:00:00"}]
    assert PR.prijmi(zle) == 0
    S.vytvor_klub("HC Domácí")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    PR.prijmi([{"id": "abcdef1234567893", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "../../../utok",
                "sport": "../../z", "kdy": "2026-12-20T10:00:00"}])
    PR.proved_vse()
    assert not list(N.KOREN.parent.glob("utok*")) and not list(N.DATABAZE.glob("utok*"))
    for p in N.SOUPISKY.glob("*.csv"):
        assert p.parent == N.SOUPISKY


def test_zlomyslne_hlaseni_nestahne_mimo_slozku(dva):
    from popisky import synchronizace as Y
    meta = {"id": "abcdef1234567890", "kdy": "../../../../tmp/x", "kdo": "../../a", "velikost": "hodně"}
    p = Y.over_pristup(N.nacti_nastaveni()["SDILENI_REPO"])
    Y.zapis_do_repa(p["repo"], p["vetev"], {"hlaseni/x-abcdef1234567890.json": json.dumps(meta).encode(),
                                            "hlaseni/x-abcdef1234567890.zip": b"PK"}, "test")
    Y.synchronizovat(lambda *_: None)
    assert HL.seznam() == []                                       # neplatný čas → hlášení se ignoruje
    with pytest.raises(ValueError):
        HL.stahnout("abcdef1234567890")
    # platné hlášení se zlým jménem kolegy se uloží jen do složky Hlášení
    HL.odeslat("test", s_fotkami=False)
    Y.synchronizovat(lambda *_: None)
    h = HL.seznam()[0]
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav(); s["hlaseni"][h["id"]]["kdo"] = "../../../utok"; Y._uloz_stav(s)
    cil = HL.stahnout(h["id"])
    assert cil.parent.resolve() == HL.CIL.resolve()


def test_klic_se_neposle_v_hlaseni_ani_diagnostice():
    tajny = "github_pat_" + "A1b2C3d4" * 6
    r = HL.odeslat(f"Nefunguje to, můj klíč je {tajny}", log=[{"t": "10:00", "text": f"chyba {tajny}"}],
                   vysledky=[{"soubor": "a.jpg", "chyba": tajny}], s_fotkami=False)
    with zipfile.ZipFile(r["soubor"]) as z:
        vse = b"".join(z.read(n) for n in z.namelist())
    assert tajny.encode() not in vse and b"***" in vse
