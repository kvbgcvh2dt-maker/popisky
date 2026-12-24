"""Audit 7 P (24. 12. 2026): databáze vše všude zapisuje a propisuje – jeden počítač.
Po přejmenování / sloučení / smazání osoby nebo klubu nesmí nikde zůstat starý název (akce, šablony,
rozepsaný popisek, archiv bývalých hráčů, moje místní změny, „v pořádku“ u podezřelých fotek)."""
import json
from conftest import N, DATA, osoba, akce
from popisky import sprava as S, pm, sablony as SB
from popisky.databaze import Databaze, normalizuj
from popisky.kody import import_kodu, nacti as nacti_kody, oznac_mistni, mistni_kdy
from test_zz_audit_d_prestupy import api  # noqa: F401  (fixture)


def _koncept(data):
    k = N.KOREN / ".aktualizace" / "koncept.json"
    k.parent.mkdir(parents=True, exist_ok=True)
    k.write_text(json.dumps({"zaklad": "zapas", "data": data}), encoding="utf-8")
    return k


def test_smazany_klub_zmizi_z_tymu_akci_sablon_a_konceptu(api):
    """Smazaný klub dřív zůstal v týmech akcí, šablon a rozepsaného popisku – zabíral jedno ze dvou míst
    pro tým zápasu a Upravit popisek ho nabízel, i když v databázi už není."""
    for k in ("HC Alfa", "HC Beta"):
        S.vytvor_klub(k, "Hokej")
    akce("zapas", tymy=[("HC Alfa", "bila"), ("HC Beta", "cerna")], skupiny=["Hokej"])
    SB.uloz("moje", {"tymy": [{"klub": "HC Alfa", "barva": "bila"}, {"klub": "HC Beta"}], "skupiny": ["Hokej"]})
    k = _koncept({"tymy": [{"klub": "hc alfa"}, {"klub": "HC Beta"}], "skupiny": ["Hokej"]})
    api("/api/sprava", {"op": "smaz_klub", "nazev": "HC Alfa"})
    a = N.nacti_akci(N.AKCE / "zapas.txt")
    assert [t for t, _b in a.tymy] == ["HC Beta"], a.tymy
    assert [t["klub"] for t in SB.nacti("moje")["tymy"]] == ["HC Beta"], SB.nacti("moje")
    assert [t["klub"] for t in json.loads(k.read_text(encoding="utf-8"))["data"]["tymy"]] == ["HC Beta"]


def test_prejmenovani_klubu_prenese_moje_mistni_zmeny_a_bivale_hrace():
    """Moje pozdější změna čísla má přednost před starou opravou od kolegy (soupisky/.mistni_zmeny.json)
    a funkce + text pro PM hráče, který odešel, čekají na jeho návrat (soupisky/.byvali.json) – obojí podle
    názvu klubu. Po přejmenování / sloučení klubu se to dřív ztratilo."""
    import_kodu("A10\tútočník Jan Novak z Alfy\tHC Alfa\nA11\tPetr Svoboda z Alfy\tHC Alfa", "kody.txt")
    S.nastav_sport_klubu("HC Alfa", "Hokej")
    S.vytvor_klub("HC Beta", "Hokej")
    oznac_mistni("HC Alfa", ["Petr Svoboda"])
    kdy = mistni_kdy("HC Alfa", "Petr Svoboda")
    assert kdy
    S.uloz_osobu("Jan Novak", {"klub": "HC Beta", "cislo": "7"}, cast=("klub", "cislo"))   # přestup pryč
    S.prejmenuj_klub("HC Alfa", "HC Gama")
    assert mistni_kdy("HC Gama", "Petr Svoboda") == kdy, "místní změna se po přejmenování klubu ztratila"
    S.uloz_osobu("Jan Novak", {"klub": "HC Gama", "cislo": "10"}, cast=("klub", "cislo"))  # návrat
    o = next(x for x in nacti_kody()["HC Gama"]["osoby"] if normalizuj(x["jmeno"]) == normalizuj("Jan Novak"))
    assert "útočník" in (o.get("post") or "") + (o.get("pm") or ""), f"funkce a text pro PM se po návratu nevrátily: {o}"
    # sloučení klubů: totéž
    S.vytvor_klub("HC Delta", "Hokej")
    oznac_mistni("HC Delta", ["Karel Delta"])
    kd = mistni_kdy("HC Delta", "Karel Delta")
    S.sluc_kluby("HC Delta", "HC Gama")
    assert mistni_kdy("HC Gama", "Karel Delta") == kd, "místní změna se po sloučení klubů ztratila"


def test_prejmenovani_osoby_prenese_v_poradku_u_podezrelych_fotek(api):
    """Podezřelé fotky tváří: fotka, kterou správce označil „v pořádku“, se po přejmenování osoby (i sloučení)
    nesmí ukázat znovu."""
    from popisky import podezrele as PZ
    osoba("Jan Novak", "Hokej", DATA / "obama.jpg")
    osoba("Jan Novak 2", "Hokej", DATA / "obama2.jpg")
    PZ.oznac_v_poradku(f"foto|{normalizuj('Jan Novak')}|0.jpg")
    PZ.oznac_v_poradku(f"nauceno|{normalizuj('Jan Novak 2')}|abc.jpg")
    api("/api/sprava", {"op": "uloz_osobu", "puvodni": "Jan Novak", "data": {"jmeno": "Jan Novák", "skupina": "Hokej"}})
    api("/api/sprava", {"op": "slouc_osoby", "z": "Jan Novak 2", "do": "Jan Novák"})
    ok = PZ._v_poradku()
    assert f"foto|{normalizuj('Jan Novák')}|0.jpg" in ok, ok
    assert f"nauceno|{normalizuj('Jan Novák')}|abc.jpg" in ok, ok


def test_smazani_klubu_s_hraci_a_skupiny_zrusi_znacku_novy(api):
    """Značka „nový – k doplnění“ (databaze/.nove.json) u smazaného člověka nesmí zůstat
    (znovu založený člověk stejného jména by ji zdědil)."""
    from popisky import nove
    (N.DATABAZE / ".nove.json").unlink(missing_ok=True)       # conftest tenhle soubor mezi testy nemaže
    S.vytvor_klub("HC Alfa", "Hokej")
    S.uloz_osobu(None, {"jmeno": "Jan Novak", "skupina": "Hokej", "klub": "HC Alfa", "cislo": "10"})
    osoba("Petr Politik", "Politici", DATA / "biden.jpg")
    nove.oznac("Jan Novak"); nove.oznac("Petr Politik")
    api("/api/sprava", {"op": "smaz_klub", "nazev": "HC Alfa", "i_hrace": True})
    api("/api/sprava", {"op": "smaz_skupinu", "nazev": "Politici"})
    assert not {"jan novak", "petr politik"} & set(nove.nacti()), nove.nacti()


def test_ulozeni_akce_se_starym_nazvem_klubu_po_oprave_od_spravce(api):
    """Upravit popisek je otevřené s týmem „HC Alfa“; synchronizace mezitím provede opravu správce
    (HC Alfa přejmenován na HC Gama, HC Smaz smazán). Uložení akce nesmí vrátit starý / smazaný název."""
    from popisky import synchronizace as Y
    S.vytvor_klub("HC Gama", "Hokej")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.setdefault("opravy", {}).update({
            "o1": {"id": "o1", "typ": "klub", "kdy": "2026-12-24T10:00:00", "data": {"akce": "prejmenovat", "z": "HC Alfa", "na": "HC Gama"}},
            "o2": {"id": "o2", "typ": "klub", "kdy": "2026-12-24T10:00:01", "data": {"akce": "smazat", "nazev": "HC Smaz"}}})
        Y._uloz_stav(s)
    api("/api/akce", {"nazev": "zapas", "popisek": "x", "dresy": True, "skupiny": ["Hokej"],
                      "tymy": [{"klub": "HC Alfa", "barva": "bila"}, {"klub": "HC Smaz", "barva": "cerna"}]})
    assert N.nacti_akci(N.AKCE / "zapas.txt").tymy == [("HC Gama", "bila")]
    api("/api/akce", {"nazev": "zapas2", "popisek": "x", "dresy": True, "skupiny": ["Hokej"],
                      "tymy": [{"klub": "HC Nový", "barva": "bila"}]})       # klub, který v databázi zatím není
    assert N.nacti_akci(N.AKCE / "zapas2.txt").tymy == [("HC Nový", "bila")]


def test_novy_hrac_z_uceni_kdo_je_to_je_v_souborech_pro_pm(api):
    """Učení → „Kdo je to?“ založí nového hráče s klubem a číslem. Soubory pro Photo Mechanic
    (export/Code replacements) se musí přepsat samy, stejně jako po Kontrole nebo úpravě v Databázi."""
    import shutil, time
    from popisky import kontrola as K
    from popisky.zpracovani import Popisovac
    S.vytvor_klub("HC Alfa", "Hokej")
    z = pm.nacti_zkratky(); z["HC Alfa"] = "A"; pm.uloz_zkratky(z)
    pm.obnov_cr()
    a = akce("zapas", popisek="[[Na snímku %JMENA%.]]", format_jmena="{jmeno}", skupiny=["Hokej"])
    shutil.copy(DATA / "obama2.jpg", N.VSTUP / "u1.jpg")
    p = Popisovac(a, hlaseni=lambda *_: None, na_miste=True); v = p.zpracuj(N.VSTUP / "u1.jpg", znovu=True); p.zavri()
    i = next(s["i"] for s in K.detail(v["id"])["subjekty"] if s.get("tvar", True))
    r = api("/api/uceni/pojmenovat", {"clenove": [[v["id"], i]], "jmeno": "Jan Novy", "nova": True,
                                      "data": {"skupina": "Hokej", "klub": "HC Alfa", "cislo": "9"}})
    assert r.get("hotovo") == 1, r
    cr = pm.CR_SLOZKA / "Kluby" / f"{pm._bezpecny_nazev('HC Alfa')} – code replacements.txt"
    for _ in range(80):
        if cr.exists() and "A9\tJan Novy" in cr.read_text(encoding="utf-8"):
            break
        time.sleep(0.1)
    assert "A9\tJan Novy" in cr.read_text(encoding="utf-8"), cr.read_text(encoding="utf-8")


def test_rucni_import_stareho_balicku_nevrati_prejmenovany_klub(api):
    """Ruční import databáze (.zip – např. starší záloha od kolegy) platí stejná pravidla jako synchronizace:
    klub, který správce mezitím přejmenoval, se nesmí vrátit pod starým názvem a soubory pro PM se obnoví."""
    import shutil, time
    from popisky import synchronizace as Y
    from popisky.sdileni import export_databaze
    S.vytvor_klub("HC Alfa", "Hokej")
    S.uloz_osobu(None, {"jmeno": "Jan Novak", "skupina": "Hokej", "klub": "HC Alfa", "cislo": "10"})
    z = pm.nacti_zkratky(); z["HC Alfa"] = "A"; pm.uloz_zkratky(z)
    zip_, _p = export_databaze(cil_slozka=N.KOREN.parent, nazev="stary.zip")
    S.prejmenuj_klub("HC Alfa", "HC Gama")
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s.setdefault("opravy", {})["o1"] = {"id": "o1", "typ": "klub", "kdy": "2026-12-24T10:00:00",
                                            "data": {"akce": "prejmenovat", "z": "HC Alfa", "na": "HC Gama"}}
        Y._uloz_stav(s)
    pm.obnov_cr()
    shutil.copy(zip_, N.MEZIPAMET / "import_databaze.zip")
    api("/api/db_sloucit", {})
    assert not (N.SOUPISKY / "HC Alfa.csv").exists(), "starý název klubu se importem vrátil"
    assert Databaze().osoba("Jan Novak").klub == "HC Gama"
    cr = pm.CR_SLOZKA / "Kluby"
    for _ in range(80):
        if not (cr / "HC Alfa – code replacements.txt").exists():
            break
        time.sleep(0.1)
    assert not (cr / "HC Alfa – code replacements.txt").exists(), sorted(p.name for p in cr.iterdir())


def test_obnova_zalohy_prepise_soubory_pro_pm(api):
    """Obnova místní zálohy vrátí soupisky do starého stavu – soubory pro Photo Mechanic musí odpovídat
    obnovené databázi hned, ne až po další změně."""
    import shutil, time
    from popisky import zaloha as Z
    S.vytvor_klub("HC Alfa", "Hokej")
    S.uloz_osobu(None, {"jmeno": "Jan Novak", "skupina": "Hokej", "klub": "HC Alfa", "cislo": "10"})
    z = pm.nacti_zkratky(); z["HC Alfa"] = "A"; pm.uloz_zkratky(z)
    zal, _n = Z.zalohuj()
    S.uloz_osobu("Jan Novak", {"cislo": "12"}, cast=("cislo",))
    pm.obnov_cr()
    cr = pm.CR_SLOZKA / "Kluby" / "HC Alfa – code replacements.txt"
    assert "A12\tJan Novak" in cr.read_text(encoding="utf-8")
    shutil.copy(zal, N.MEZIPAMET / "obnova.zip")
    api("/api/zaloha/obnovit", {})
    assert Databaze().osoba("Jan Novak").cislo == "10"
    for _ in range(80):
        if "A10\tJan Novak" in cr.read_text(encoding="utf-8"):
            break
        time.sleep(0.1)
    assert "A10\tJan Novak" in cr.read_text(encoding="utf-8"), cr.read_text(encoding="utf-8")
