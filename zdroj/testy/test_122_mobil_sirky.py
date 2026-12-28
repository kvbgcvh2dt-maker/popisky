"""Mobilní správa na různě velkých telefonech, na šířku a ve tmavém vzhledu; dlouhé názvy klubů a osob.
Nevratná akce nikdy není hlavní tlačítko."""
from conftest import DATA, osoba
from popisky import mobil as M, sprava as S, pm, zameny as ZM, nastaveni as N
from test_26_spravci_opravy import svet, _sync   # noqa: F401
from test_33_mobilni_sprava import _spravce
from test_34_mobil_stranka import web    # noqa: F401
from test_114_mobil_nastroje import _podezrele, bez_provereni   # noqa: F401
from test_zz_audit10_m_stranka import _otevri, _rozmery

DLOUHE = "Maximilián Alexandr Konstantin Ferdinand Hohenzollern-Sigmaringen"
KLUB = "Tělovýchovná jednota Sokol Horní Dolní nad Dlouhou Řekou – ženy A"


def test_ruzne_sirky_telefonu(svet, web):
    from playwright.sync_api import sync_playwright
    _spravce(svet)
    for k in (KLUB, "HC Hosté"):
        S.vytvor_klub(k, "Hokej")
    osoba(DLOUHE, "Hokej", DATA / "obama.jpg", popis="předseda Mezinárodní komise pro velmi dlouhé názvy funkcí")
    osoba("Bedřich Druhý", "Hokej", DATA / "biden.jpg")
    osoba("Cyril Bezklubu", "Hokej", DATA / "obama2.jpg")
    S._zapis_soupisku(KLUB, [("9", DLOUHE, ""), ("12", "Bedřich Druhý", "")])
    pm.uloz_zkratky({KLUB: "H", "HC Hosté": "H"})
    ZM.zapis([{"spatne": N.normalizuj(DLOUHE), "spravne": N.normalizuj("Bedřich Druhý"), "zid": f"z{i}", "i": 0} for i in range(3)])
    _podezrele("Bedřich Druhý")
    odkaz = M.propojit()["odkaz"]
    _sync()
    chyby, spatne = [], []
    with sync_playwright() as p:
        b = p.webkit.launch()
        for sirka, vyska in ((320, 568), (375, 667), (430, 932), (844, 390)):
            ctx = b.new_context(viewport={"width": sirka, "height": vyska}, has_touch=True, is_mobile=True, color_scheme="dark")
            pg = _otevri(ctx, svet, web, odkaz, chyby)

            def zkus(kde):
                pg.wait_for_timeout(120)
                r = _rozmery(pg)
                if r["male"] or r["pismo"] or r["sirka"] > sirka or r["sheet"] > sirka:
                    spatne.append((sirka, kde, r))
                pg.screenshot(path=f"/tmp/mob-{sirka}-{kde}.png")
            zavri = "()=>document.querySelector('#sheet').click()"
            for v in ("prehled", "osoby", "kontrola", "historie"):
                pg.tap(f"nav button[data-v={v}]"); zkus(v)
            pg.tap("nav button[data-v=kontrola]")
            for c, polozka in (("kluby", "[data-kl]"), ("foto", "[data-f]"), ("zameny", "[data-z]")):
                pg.tap(f"#dilky [data-c={c}]"); pg.wait_for_selector(polozka); zkus(c)
                pg.locator(polozka).first.tap(); pg.wait_for_selector("#sheet.on"); zkus(c + "-detail"); pg.evaluate(zavri)
            pg.tap("nav button[data-v=osoby]"); pg.locator("#seznam [data-o]", has_text="Maxim").tap(); pg.wait_for_selector("#dUpr"); zkus("detail")
            pg.tap("#dSm"); pg.wait_for_selector("#mOk"); zkus("smazat")
            assert "pri" not in pg.get_attribute("#mOk", "class") and "pri" in pg.get_attribute("#mZ", "class")
            pg.tap("#mZ"); pg.tap("#dUpr"); pg.wait_for_selector("#uOk"); zkus("upravit")
            ctx.close()
        b.close()
    assert not chyby and not spatne, (chyby, spatne)
