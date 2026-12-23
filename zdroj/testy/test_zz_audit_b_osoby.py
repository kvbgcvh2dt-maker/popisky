"""Audit B (23. 12. 2026): přejmenování osoby, stejné jméno ve dvou klubech, hromadné úpravy, přestupy trenérů,
paměť importů, titulní fotka, idempotence a souběh. Testy, které na 2.8.3 selhávají, dokazují chybu."""
import json
import shutil
import threading
from conftest import N, DATA, osoba
from popisky import sprava as S, prestupy as PR, nove
from popisky.databaze import Databaze, nacti_soupisku, normalizuj


def _sp(klub):
    return nacti_soupisku(N.SOUPISKY / f"{klub}.csv")


def _soupiska(klub, *hraci):
    (N.SOUPISKY / f"{klub}.csv").write_text("cislo;jmeno;post\n" + "".join(f"{c};{j};\n" for c, j in hraci), encoding="utf-8")


# ---------------------------------------------------------------- 2. stejný člověk ve dvou klubech
def test_prejmenovani_hrace_ve_dvou_soupiskach(monkeypatch):
    """Hráč je v klubu (HC Test č. 10) i v reprezentaci (Česko U20 č. 5). Oprava diakritiky ho nesmí vyřadit
    z jedné soupisky ani zapsat falešný přestup (ten by se rozeslal kolegům)."""
    prestupy = []
    monkeypatch.setattr(PR, "zaznamenej", lambda *a, **k: prestupy.append(a))
    _soupiska("HC Test", ("10", "Jan Novak"))
    _soupiska("Česko U20", ("5", "Jan Novak"))
    osoba("Jan Novak", "Hokej", DATA / "obama.jpg")
    S.uloz_osobu("Jan Novak", {"jmeno": "Jan Novák"}, cast=["jmeno"])       # oprava od správce (synchronizace)
    assert ("10", "Jan Novák", "") in _sp("HC Test"), _sp("HC Test")
    assert ("5", "Jan Novák", "") in _sp("Česko U20"), _sp("Česko U20")
    assert not prestupy, prestupy


def test_ulozeni_z_okna_osoby_ve_dvou_soupiskach(monkeypatch):
    """Totéž přes okno Upravit osobu (UI posílá klub a číslo, které Databáze ukazuje)."""
    prestupy = []
    monkeypatch.setattr(PR, "zaznamenej", lambda *a, **k: prestupy.append(a))
    _soupiska("HC Test", ("10", "Jan Novak"))
    _soupiska("Česko U20", ("5", "Jan Novak"))
    osoba("Jan Novak", "Hokej", DATA / "obama.jpg")
    o = Databaze().osoba("Jan Novak")
    S.uloz_osobu("Jan Novak", {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": o.klub, "cislo": o.cislo,
                               "strana": "", "popis": ""})
    assert len([1 for k in ("HC Test", "Česko U20") for c, j, _p in _sp(k) if j == "Jan Novák"]) == 2, \
        (_sp("HC Test"), _sp("Česko U20"))
    assert not prestupy, prestupy


# ---------------------------------------------------------------- 5. hromadná úprava / přestup trenéra
def test_prestup_trenera_bez_cisla_zachova_funkci():
    """Trenér z kódů PM (bez čísla, bez složky) přestoupí hromadnou úpravou do jiného klubu: funkce „trenér“ zůstane."""
    from popisky.pm import import_kodu
    _soupiska("HC Domácí")
    import_kodu("D1\tJan Hráč z Domácích\nDT\ttrenér Petr Kouč z Domácích", "HC Domácí.txt")
    _soupiska("HC Hosté")
    assert Databaze().osoba("Petr Kouč").funkce("cs") == "trenér"
    r = S.hromadne(["Petr Kouč"], {"klub": "HC Hosté"})
    assert r["upraveno"] == 1, r
    o = Databaze().osoba("Petr Kouč")
    assert o.klub == "HC Hosté"
    assert o.popisy.get("cs") == "trenér", o.popisy


def test_hromadne_skupina_pro_vic_lidi_najednou():
    """Ověření (má projít): hromadná změna skupiny 3 lidí – fotky, info i soupiska zůstanou."""
    _soupiska("HC Test", ("1", "Adam A"), ("2", "Bedrich B"))
    osoba("Adam A", "Ostatní", DATA / "obama.jpg", popis="útočník")
    osoba("Bedrich B", "Ostatní", DATA / "biden.jpg")
    osoba("Cyril C", "Politici", DATA / "obama2.jpg", strana="ANO")
    r = S.hromadne(["Adam A", "Bedrich B", "Cyril C"], {"skupina": "Hokej"})
    assert r == {"upraveno": 3, "chyby": []}
    db = Databaze()
    for j in ("Adam A", "Bedrich B", "Cyril C"):
        assert db.osoba(j).skupina == "Hokej" and len(db.osoba(j).reference) == 1
    assert db.osoba("Adam A").popisy == {"cs": "útočník"} and db.osoba("Cyril C").strana == "ANO"
    assert len(_sp("HC Test")) == 2


# ---------------------------------------------------------------- 1. přejmenování – fotky, naučené, titulní, paměť importů
def test_prejmenovani_diakritiky_titulni_a_pamet_importu():
    """Matous Babka → Matouš Bábka: fotky, titulní fotka, značka Nový a paměť importů jdou s ním,
    opakovaný import stejné fotky po přejmenování nic nezdvojí."""
    _soupiska("HC Test", ("23", "Matous Babka"))
    data1, data2 = (DATA / "obama.jpg").read_bytes(), (DATA / "obama2.jpg").read_bytes()
    S.importuj_fotku("Matous Babka", "23_matous_babka.jpg", data1, "Hokej")
    f2 = S.importuj_fotku("Matous Babka", "matous_babka_2.jpg", data2, "Hokej")["soubor"]
    S.nastav_titulni("Matous Babka", f2)
    nove.oznac("Matous Babka")
    S.uloz_osobu("Matous Babka", {"jmeno": "Matouš Bábka"}, cast=["jmeno"])
    db = Databaze()
    assert "matous babka" not in db.osoby
    o = db.osoba("Matouš Bábka")
    assert o.cislo == "23" and len(o.reference) == 2
    assert S.titulni_foto(normalizuj(o.jmeno), o)[0] == f2
    # opakovaný import po přejmenování – nic nového
    r = S.importuj_fotku("Matouš Bábka", "23_matous_babka.jpg", data1, "Hokej")
    assert r.get("stejna"), r
    assert len(S.fotky_osoby("Matouš Bábka")) == 2


def test_pamet_importu_po_prejmenovani_a_slouceni():
    """Drobnost: paměť importů (importy_fotek.json) po přejmenování / sloučení ukazuje na staré jméno.
    Opakovaný import to zatím zachrání porovnáním obrazu, ale paměť je k ničemu a jen roste."""
    _soupiska("HC Test", ("23", "Matous Babka"))
    S.importuj_fotku("Matous Babka", "23_matous_babka.jpg", (DATA / "obama.jpg").read_bytes(), "Hokej")
    S.uloz_osobu("Matous Babka", {"jmeno": "Matouš Bábka"}, cast=["jmeno"])
    _p, idx = S._importy()
    assert all(normalizuj(v[0]) == "matouš bábka" for v in idx.values()), idx


def test_zmena_jen_velikosti_pismen():
    """„matouš bábka“ → „Matouš Bábka“: jedna osoba, fotky, soupiska i naučené zůstanou."""
    _soupiska("HC Test", ("23", "matouš bábka"))
    osoba("matouš bábka", "Hokej", DATA / "obama.jpg")
    S.uloz_osobu("matouš bábka", {"jmeno": "Matouš Bábka"}, cast=["jmeno"])
    db = Databaze()
    assert [o.jmeno for o in db.osoby.values()] == ["Matouš Bábka"]
    assert db.osoba("Matouš Bábka").cislo == "23" and len(db.osoba("Matouš Bábka").reference) == 1
    assert (N.TVARE / "Hokej" / "Matouš Bábka").is_dir()


def test_prejmenovani_tam_a_zpet_idempotentni():
    """7. A → B → A: nic se neztratí ani nezdvojí."""
    _soupiska("HC Test", ("23", "Matous Babka"))
    osoba("Matous Babka", "Hokej", DATA / "obama.jpg", DATA / "obama2.jpg", popis="útočník")
    S.uloz_osobu("Matous Babka", {"jmeno": "Matouš Bábka"}, cast=["jmeno"])
    S.uloz_osobu("Matouš Bábka", {"jmeno": "Matous Babka"}, cast=["jmeno"])
    db = Databaze()
    assert sorted(db.osoby) == ["matous babka"]
    o = db.osoba("Matous Babka")
    assert len(o.reference) == 2 and o.cislo == "23" and o.popisy == {"cs": "útočník"}
    assert not list((N.TVARE / "Hokej").glob("*.presun"))


def test_opakovany_import_stejnych_fotek():
    """7. Stejná složka fotek importovaná dvakrát (i po smazání paměti importů) – žádná fotka navíc."""
    _soupiska("HC Test", ("23", "Matous Babka"))
    for _ in range(2):
        for n in ("obama.jpg", "obama2.jpg"):
            S.importuj_fotku("Matous Babka", n, (DATA / n).read_bytes(), "Hokej")
    assert len(S.fotky_osoby("Matous Babka")) == 2
    (N.DATABAZE / ".mezipamet" / "importy_fotek.json").unlink()
    for n in ("obama.jpg", "obama2.jpg"):
        assert S.importuj_fotku("Matous Babka", n, (DATA / n).read_bytes(), "Hokej").get("stejna")
    assert len(S.fotky_osoby("Matous Babka")) == 2


# ---------------------------------------------------------------- 3. sloučení
def test_slouceni_duplicity_z_importu_nic_neztrati():
    """Import založil „Matous Babka“ (Ostatní, fotka A), v klubu je „Matouš Bábka“ č. 23, útočník, fotka A i B.
    Po sloučení: jedna osoba, fotka A jen jednou, číslo, klub a funkce zůstanou."""
    _soupiska("HC Test", ("23", "Matouš Bábka"))
    osoba("Matouš Bábka", "Hokej", DATA / "obama.jpg", DATA / "biden.jpg", popis="útočník")
    osoba("Matous Babka", "Ostatní", DATA / "obama.jpg")
    S.slouc_osoby("Matous Babka", "Matouš Bábka")
    db = Databaze()
    assert sorted(db.osoby) == ["matouš bábka"]
    o = db.osoba("Matouš Bábka")
    assert len(o.reference) == 2 and o.cislo == "23" and o.klub == "HC Test" and o.popisy == {"cs": "útočník"}


def test_slouceni_opacnym_smerem_prevezme_cislo():
    """Sloučení zdroj (v klubu č. 23, funkce) → cíl (jen fotka): cíl převezme klub, číslo i funkci."""
    _soupiska("HC Test", ("23", "Matouš Bábka"))
    osoba("Matouš Bábka", "Hokej", DATA / "biden.jpg", popis="útočník")
    osoba("Matous Babka", "Ostatní", DATA / "obama.jpg")
    S.slouc_osoby("Matouš Bábka", "Matous Babka")
    o = Databaze().osoba("Matous Babka")
    assert o.cislo == "23" and o.klub == "HC Test" and o.popisy == {"cs": "útočník"} and len(o.reference) == 2


# ---------------------------------------------------------------- 4. smazání a znovuzaložení
def test_smazani_a_znovuzalozeni_stejneho_jmena():
    """Smazaná osoba založená znovu nesmí zdědit starou titulní fotku ani paměť importů / naučené tváře."""
    _soupiska("HC Test", ("23", "Jan Novy"))
    data = (DATA / "obama.jpg").read_bytes()
    S.importuj_fotku("Jan Novy", "jan_novy.jpg", data, "Hokej")
    f2 = S.importuj_fotku("Jan Novy", "jan_novy_2.jpg", (DATA / "obama2.jpg").read_bytes(), "Hokej")["soubor"]
    S.nastav_titulni("Jan Novy", f2)
    S.smaz_osoby(["Jan Novy"])
    assert Databaze().osoba("Jan Novy") is None
    S.uloz_osobu(None, {"jmeno": "Jan Novy", "skupina": "Hokej", "klub": "HC Test", "cislo": "23"})
    assert S.importuj_fotku("Jan Novy", "jan_novy.jpg", data, "Hokej").get("stejna") is None
    assert len(S.fotky_osoby("Jan Novy")) == 1


def test_smazani_osoby_smaze_titulni_fotku():
    """Drobnost: po smazání osoby zůstane v .titulni.json její volba (znovu založená osoba ji zdědí)."""
    S.importuj_fotku("Jan Novy", "a.jpg", (DATA / "obama.jpg").read_bytes(), "Hokej")
    f2 = S.importuj_fotku("Jan Novy", "b.jpg", (DATA / "obama2.jpg").read_bytes(), "Hokej")["soubor"]
    S.nastav_titulni("Jan Novy", f2)
    S.smaz_osoby(["Jan Novy"])
    assert normalizuj("Jan Novy") not in S.nacti_titulni(), S.nacti_titulni()


# ---------------------------------------------------------------- 6. souběh
def test_soubeh_uprav_soupisky_nic_neztrati():
    """Dva požadavky naráz (např. „čísla z názvů fotek“ pro 20 hráčů a úprava jiných 20 hráčů v druhém okně /
    oprava ze synchronizace na pozadí): soupiska nesmí přijít o hráče ani o změny.
    _zapis_soupisku zapisuje soubor přímo (není atomický) a /api/sprava nemá zámek → čtení useknutého souboru."""
    hraci = [(str(i), f"Hrac {i:02d}") for i in range(1, 41)]
    _soupiska("HC Test", *hraci)
    chyby = []

    def zmen(od, do):
        for i in range(od, do):
            try:
                S.uloz_osobu(f"Hrac {i:02d}", {"klub": "HC Test", "cislo": str(i + 50)}, cast=("klub", "cislo"))
            except Exception as e:  # noqa: BLE001
                chyby.append(repr(e))
    vl = [threading.Thread(target=zmen, args=(1, 21)), threading.Thread(target=zmen, args=(21, 41))]
    for t in vl:
        t.start()
    for t in vl:
        t.join()
    sp = _sp("HC Test")
    assert len(sp) == 40 and not chyby, f"na soupisce zbylo {len(sp)} ze 40 hráčů; chyby: {chyby[:3]}"
    assert sorted(int(c) for c, _j, _p in sp) == list(range(51, 91)), sorted(int(c) for c, _j, _p in sp)


def test_soubeh_pameti_importu():
    """Paměť importů (importy_fotek.json) – dva importy naráz nesmí přepsat záznamy toho druhého."""
    def zapis(i):
        S.zapamatuj_import(f"Osoba {i}", f"data-{i}".encode(), f"{i}.jpg")
    vl = [threading.Thread(target=zapis, args=(i,)) for i in range(40)]
    for t in vl:
        t.start()
    for t in vl:
        t.join()
    _p, idx = S._importy()
    assert len(idx) == 40, f"zapamatováno {len(idx)} ze 40 importů"


def test_zmena_sportu_klubu_presune_hrace_do_skupiny():
    """Ověření (má projít): sport klubu Fotbal → hráči (se složkou, bez složky, trenér z kódů) ve skupině Fotbal,
    čísla, kódy a funkce zůstanou. Stejný postup jako server op sport_klubu."""
    from popisky.pm import import_kodu
    _soupiska("FC Test", ("7", "Ota Sedm"))
    osoba("Ota Sedm", "Ostatní", DATA / "obama.jpg", popis="záložník")
    import_kodu("F7\tOta Sedm z Testu\nF9\tDan Devet z Testu\nFT\ttrenér Ivo Kouč z Testu", "FC Test.txt")
    S.nastav_sport_klubu("FC Test", "Fotbal")
    hraci = [o.jmeno for o in Databaze().osoby.values() if o.klub == "FC Test" and o.skupina != "Fotbal"]
    r = S.hromadne(hraci, {"skupina": "Fotbal"})
    assert r["upraveno"] == 3 and not r["chyby"], r
    db = Databaze()
    assert {o.jmeno: (o.skupina, o.cislo, o.kod) for o in db.osoby.values()} == {
        "Ota Sedm": ("Fotbal", "7", "F7"), "Dan Devet": ("Fotbal", "9", "F9"), "Ivo Kouč": ("Fotbal", "", "FT")}
    assert db.osoba("Ota Sedm").popisy == {"cs": "záložník"} and db.osoba("Ivo Kouč").funkce("cs") == "trenér"
