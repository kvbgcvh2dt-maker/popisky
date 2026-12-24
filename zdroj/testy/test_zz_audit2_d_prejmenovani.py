"""Audit 2 (D): přejmenování / sloučení klubu a skupiny se musí propsat všude, kde se název používá –
i do mých šablon popisků, do rozpracovaného popisku a do naučených barev dresů akce; zkratka klubu pro PM
se ověří (tabulátor / nový řádek by rozbil soubor Code Replacements)."""
import json, urllib.request, urllib.error
import pytest
from conftest import N, DATA, osoba, akce, hlavicky_aplikace
from popisky import server, sablony as SB, sprava as S


def _api(port, path, d=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if d is None else json.dumps(d).encode(),
                                 hlavicky_aplikace(d is not None))
    try:
        return json.loads(urllib.request.urlopen(req).read())
    except urllib.error.HTTPError as e:
        return {"_kod": e.code, **json.loads(e.read())}


def _koncept():
    return N.KOREN / ".aktualizace" / "koncept.json"


def test_prejmenovani_klubu_v_sablonach_konceptu_a_barvach():
    (N.SOUPISKY / "HC Stary.csv").write_text("9;Jan Hrac\n", encoding="utf-8")
    akce("Zapas", popisek="Zapas", tymy=[("HC Stary", "bila")], dresy=True)
    SB.uloz("Hokej", {"popisek": "x", "dresy": True, "tymy": [{"klub": "HC Stary", "barva": "bila"}, {"klub": "Jiny", "barva": ""}]})
    _koncept().parent.mkdir(parents=True, exist_ok=True)
    _koncept().write_text(json.dumps({"zaklad": "", "data": {"tymy": [{"klub": "HC Stary", "barva": ""}]}}), encoding="utf-8")
    N.MEZIPAMET.mkdir(parents=True, exist_ok=True)
    (N.MEZIPAMET / "barvy-Zapas.json").write_text(json.dumps({"HC Stary": [[1, 2, 3]]}))
    assert S.prejmenuj_klub("HC Stary", "HC Novy") == "HC Novy"
    assert [k for k, _ in N.nacti_akci(N.AKCE / "Zapas.txt").tymy] == ["HC Novy"]
    assert [t["klub"] for t in SB.nacti("Hokej")["tymy"]] == ["HC Novy", "Jiny"]
    assert SB.nacti("Hokej")["tymy"][0]["barva"] == "bila"
    assert json.loads(_koncept().read_text(encoding="utf-8"))["data"]["tymy"][0]["klub"] == "HC Novy"
    assert json.loads((N.MEZIPAMET / "barvy-Zapas.json").read_text()) == {"HC Novy": [[1, 2, 3]]}


def test_slouceni_klubu_v_sablone():
    (N.SOUPISKY / "HC A.csv").write_text("9;Jan Hrac\n", encoding="utf-8")
    (N.SOUPISKY / "HC B.csv").write_text("10;Petr Druhy\n", encoding="utf-8")
    SB.uloz("Derby", {"tymy": [{"klub": "HC A", "barva": "bila"}, {"klub": "HC B", "barva": "modra"}]})
    S.sluc_kluby("HC A", "HC B")
    assert [t["klub"] for t in SB.nacti("Derby")["tymy"]] == ["HC B"]       # bez dvojí položky


def test_skupina_v_sablone_a_pri_presunu_lidi():
    osoba("Anna Prvni", "Politici", DATA / "obama.jpg")
    akce("Volby", popisek="x", skupiny=["Politici"])
    SB.uloz("Snemovna", {"skupiny": ["Politici"]})
    S.prejmenuj_skupinu("Politici", "Poslanci")
    assert SB.nacti("Snemovna")["skupiny"] == ["Poslanci"]
    # smazání skupiny s přesunem lidí: akce i šablony čekají lidi v nové skupině
    osoba("Bara Druha", "Senat", DATA / "biden.jpg")
    akce("Senat", popisek="x", skupiny=["Senat"])
    SB.uloz("Senat", {"skupiny": ["Senat"]})
    S.smaz_skupinu("Senat", presunout_do="Poslanci")
    assert N.nacti_akci(N.AKCE / "Senat.txt").skupiny == ["Poslanci"]
    assert SB.nacti("Senat")["skupiny"] == ["Poslanci"]


def test_zkratka_klubu_overeni():
    (N.SOUPISKY / "HC Test.csv").write_text("9;Jan Hrac\n", encoding="utf-8")
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano")]:
        N.nastav_hodnotu(k, v)
    srv, port = server.spust_server(0)
    try:
        # po sloučení s auditem A: zkratka se vyčistí (jen písmena, max. 6) a vrátí se, jak byla uložena
        assert _api(port, "/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": "a\tb"}).get("zkratka") == "ab"
        assert _api(port, "/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": "x" * 61}).get("zkratka") == "x" * 6
        assert _api(port, "/api/sprava", {"op": "zkratka_klubu", "klub": "Neexistuje", "zkratka": "n"}).get("_kod") == 400
        assert _api(port, "/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": " h "}).get("ok")
        from popisky.pm import nacti_zkratky
        assert nacti_zkratky() == {"HC Test": "h"}
        assert _api(port, "/api/sprava", {"op": "zkratka_klubu", "klub": "HC Test", "zkratka": ""}).get("ok")
        assert "HC Test" not in nacti_zkratky()                     # prázdná = zrušit (stejně jako u kolegů)
    finally:
        srv.shutdown()
