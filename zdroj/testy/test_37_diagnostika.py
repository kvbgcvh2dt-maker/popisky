"""1.8.2: diagnostika pro podporu a odolnost proti chybám Apple Vision."""
import json, zipfile
import cv2
import pytest
from conftest import N, DATA, osoba
from popisky import diagnostika as DG, dresy


def test_export_bez_tajnosti_a_s_fotkami(tmp_path):
    N.nastav_hodnotu("SDILENI_TOKEN_TEST", "github_pat_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456")
    DG.zapis("token github_pat_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456 se nesmí objevit")
    try:
        raise ValueError("NSInvalidArgumentException - key does not exist")
    except ValueError as e:
        DG.zapis_vyjimku("fotka KAB_0145.JPG", e)
    slozka = tmp_path / "vstup"; slozka.mkdir()
    (slozka / "a.jpg").write_bytes((DATA / "biden.jpg").read_bytes())
    (slozka / "b.jpg").write_bytes((DATA / "two_people.jpg").read_bytes())
    vys = [{"soubor": "a.jpg", "chyba": "NSInvalidArgumentException - key does not exist"},
           {"soubor": "b.jpg", "kontrola": ["x"], "osob": 0, "cesta": str(slozka / "b.jpg")},
           {"soubor": "c.jpg", "osob": 1}]
    cil = DG.export(vys, [{"t": "12:00", "text": "Akce: Hokej"}], slozka, s_fotkami=True, cil_slozka=tmp_path)
    with zipfile.ZipFile(cil) as z:
        jmena = set(z.namelist())
        obsah = "".join(z.read(n).decode("utf-8", "replace") for n in jmena if not n.endswith(".jpg"))
        assert {"system.json", "nastaveni.json", "denik.log", "posledni_beh.json", "fotky/a.jpg", "fotky/b.jpg",
                "fotky/rozbor.json"} <= jmena
        uniky = [n for n in jmena if not n.endswith(".jpg") and "github_pat_ABCDEF" in z.read(n).decode("utf-8", "replace")]
        assert not uniky
        assert "key does not exist" in z.read("denik.log").decode() and "Traceback" in z.read("denik.log").decode()
        rozbor = json.loads(z.read("fotky/rozbor.json"))
        assert rozbor["b.jpg"]["tvare"]["vybrane"] and rozbor["a.jpg"]["duvod"] == "chyba"
        assert max(cv2.imdecode(__import__("numpy").frombuffer(z.read("fotky/a.jpg"), "uint8"), 1).shape[:2]) <= 1600
        si = json.loads(z.read("system.json"))
        assert si["verze_programu"] and "opencv" in si


def test_chyba_vision_neshodi_fotku(monkeypatch):
    """Simulace macOS, kde Vision hází výjimku: čtení čísel vrátí prázdno, zapíše se a po 3 selháních se vypne."""
    dresy.reset_stavu()
    def boom(*a, **k):
        raise RuntimeError("NSInvalidArgumentException - key does not exist")
    monkeypatch.setattr(dresy, "_precti_cisla", boom)
    monkeypatch.setattr(dresy, "_najdi_postavy", boom)
    img = cv2.imread(str(DATA / "biden.jpg"))
    for _ in range(3):
        assert dresy.precti_cisla(img) == [] and dresy.najdi_postavy(img) == []
    assert dresy.STAV["vypnuto"] and "key does not exist" in dresy.STAV["chyba"]
    assert "Apple Vision" in DG.DENIK.read_text(encoding="utf-8")
    dresy.reset_stavu()


def test_zpracovani_s_dresy_kdyz_vision_pada(monkeypatch):
    """Celé zpracování s popiskem s čísly dresů: fotky se popíšou (podle tváří), žádná nemá CHYBU."""
    from conftest import akce
    from popisky import server
    osoba("Joe Biden", "Politici", DATA / "biden.jpg")
    monkeypatch.setattr(dresy, "DOSTUPNE", True)
    def boom(*a, **k):
        raise RuntimeError("NSInvalidArgumentException - key does not exist")
    monkeypatch.setattr(dresy, "_precti_cisla", boom)
    monkeypatch.setattr(dresy, "_najdi_postavy", boom)
    a = akce("Hokej test", tymy=[("HC Test", "bílá")])
    vstup = N.KOREN / "vstup_t"; vstup.mkdir(exist_ok=True)
    (vstup / "1.jpg").write_bytes((DATA / "biden.jpg").read_bytes())
    server.ULOHA.reset()
    server._popis_bez(a.nazev, vstup, znovu=True, hlidat=False, nanecisto=True)
    vys = server.ULOHA.vysledky
    assert vys and not any(v.get("chyba") for v in vys), vys
