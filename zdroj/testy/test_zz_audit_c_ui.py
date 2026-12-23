"""Audit C (2.8.2/2.8.3): „Přidat fotky podle názvů“ v UI – okrajové případy, které fotograf potká v praxi."""
import json, shutil, time, unicodedata
from conftest import N, DATA
from popisky import server, sprava as S
from popisky.databaze import Databaze, nacti_soupisku


def _priprav(soupiska="cislo;jmeno;post\n1;Viktor Budínský;\n7;Petr Starý;\n"):
    for k, v in [("PRUVODCE_HOTOVO", "ano"), ("MOJE_DOTAZ", "ano"), ("NOVINKY_VIDENE", (N.PROGRAM / "verze.txt").read_text().strip())]:
        N.nastav_hodnotu(k, v)
    (N.SOUPISKY / "HC Test.csv").write_text(soupiska, encoding="utf-8")


def _soupiska():
    return {j: c for c, j, _p in nacti_soupisku(N.SOUPISKY / "HC Test.csv")}


def _cekej_toast(pg, text, limit=40):
    konec = time.time() + limit
    while time.time() < konec:
        if text in pg.inner_text("#toast"):
            return pg.inner_text("#toast")
        pg.wait_for_timeout(250)
    return pg.inner_text("#toast")


class _Ui:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.srv, port = server.spust_server(0)
        self.p = sync_playwright().start(); self.b = self.p.chromium.launch()
        self.pg = self.b.new_page(viewport={"width": 1300, "height": 900})
        self.chyby = []; self.pg.on("pageerror", lambda e: self.chyby.append(str(e)))
        self.pg.goto(f"http://127.0.0.1:{port}/"); self.pg.wait_for_timeout(700)
        self.pg.click('nav a[data-p="db"]'); self.pg.wait_for_timeout(900)

    def otevri(self, soubory, klub="HC Test"):
        self.pg.evaluate("()=>nactiDb()"); self.pg.wait_for_timeout(600)
        with self.pg.expect_file_chooser() as fc:
            self.pg.evaluate(f"()=>{{fotkyPodleJmen({json.dumps(klub)})}}")
        fc.value.set_files([str(s) for s in soubory]); self.pg.wait_for_timeout(700)

    def zavri(self):
        self.b.close(); self.p.stop(); self.srv.shutdown()


def _kopie(tmp_path, mapa):
    out = []
    for n, src in mapa.items():
        shutil.copy(DATA / src, tmp_path / n); out.append(tmp_path / n)
    return out


def test_dve_fotky_tehoz_noveho_hrace(tmp_path):
    """viktor_novy.jpg + viktor_novy_2.jpg: jeden nový hráč se dvěma fotkami a bez hlášky „1 se nepodařilo“."""
    _priprav()
    sb = _kopie(tmp_path, {"viktor_novy.jpg": "obama.jpg", "viktor_novy_2.jpg": "obama2.jpg"})
    ui = _Ui()
    try:
        ui.otevri(sb)
        assert ui.pg.locator("#dlg tr.fpj-novy").count() == 2
        ui.pg.click("#dlg .btn.pri")
        t = _cekej_toast(ui.pg, "Vrátit")
        print("\ntoast:", t)
        assert sum(1 for o in Databaze().osoby.values() if o.jmeno == "Viktor Novy") == 1
        assert len(S.fotky_osoby("Viktor Novy")) == 2
        assert "nepodařilo" not in t, t
    finally:
        ui.zavri()


def test_nazvy_z_fotoaparatu_nejsou_novi_hraci(tmp_path):
    """Ve výběru omylem i fotky z foťáku / mobilu: DSC_0034.jpg → „DSC 0“, IMG_1234.jpg → „IMG 1“,
    snímek obrazovky → zelený „nový“. Jsou předem zaškrtnutí a po Uložit vzniknou jako hráči týmu."""
    _priprav()
    sb = _kopie(tmp_path, {"DSC_0034.jpg": "obama.jpg", "IMG_1234.jpg": "biden.jpg",
                           "Snímek obrazovky 2026-12-23 v 18.49.10.png": "alex-lacamoire.png", "petr_stary.jpg": "obama2.jpg"})
    ui = _Ui()
    try:
        ui.otevri(sb)
        novi = ui.pg.eval_on_selector_all("#dlg tr.fpj-novy", "e=>e.map(r=>[r.cells[1].textContent, r.querySelector('.fpj-j').value, r.querySelector('input[type=checkbox]').checked])")
        print("\nnoví v okně:", novi)
        assert not [n for n in novi if n[2]], f"názvy z fotoaparátu jsou předem zaškrtnutí jako noví hráči: {novi}"
    finally:
        ui.zavri()


def test_prijmeni_velkymi_napred(tmp_path):
    """KOVALČÍK_Rastislav.jpg (agenturní zápis): hráč se založí jako „Rastislav Kovalčík“, ale fotka se k němu nepřidá."""
    _priprav()
    sb = _kopie(tmp_path, {"KOVALČÍK_Rastislav.jpg": "obama.jpg"})
    ui = _Ui()
    try:
        ui.otevri(sb)
        print("\nnavržené jméno:", ui.pg.input_value("#dlg .fpj-j"))
        ui.pg.click("#dlg .btn.pri")
        t = _cekej_toast(ui.pg, "Vrátit"); print("toast:", t)
        jm = [o.jmeno for o in Databaze().osoby.values() if "ovalč" in o.jmeno.lower()]
        assert jm, "hráč nevznikl"
        assert len(S.fotky_osoby(jm[0])) == 1, f"{jm[0]} vznikl bez fotky; toast: {t}"
    finally:
        ui.zavri()


def test_cislo_uvolnene_v_teze_davce(tmp_path):
    """Petr Starý má 7. Dávka: 8_petr_stary.jpg (zaškrtnu „změnit na č. 8“) + 7_novy_hrac.jpg.
    Nový hráč má dostat 7, které Petr uvolnil – založení ale proběhne dřív než změna čísel, takže 7 nedostane."""
    _priprav()
    sb = _kopie(tmp_path, {"8_petr_stary.jpg": "obama.jpg", "7_novy_hrac.jpg": "biden.jpg"})
    ui = _Ui()
    try:
        ui.otevri(sb)
        assert "změnit na č. 8 (dosud 7)" in ui.pg.inner_text("#dlg")
        ui.pg.locator("#dlg .fpj-cz").check()
        ui.pg.click("#dlg .btn.pri")
        _cekej_toast(ui.pg, "Vrátit")
    finally:
        ui.zavri()
    s = _soupiska(); print("\nsoupiska:", s)
    assert s.get("Petr Starý") == "8"
    assert s.get("Novy Hrac") == "7", s


def test_nfd_nazev_souboru_z_macu(tmp_path):
    """Název souboru rozložený (NFD) jako z macOS: nový hráč se uloží s rozloženými znaky."""
    _priprav()
    n = unicodedata.normalize("NFD", "23_Vít_Škrkoň.jpg")
    shutil.copy(DATA / "obama.jpg", tmp_path / n)
    ui = _Ui()
    try:
        ui.otevri([tmp_path / n])
        ui.pg.click("#dlg .btn.pri")
        _cekej_toast(ui.pg, "Vrátit")
    finally:
        ui.zavri()
    jm = [j for j in _soupiska() if "krko" in j]
    assert jm and unicodedata.is_normalized("NFC", jm[0]), [ascii(j) for j in jm]


def test_vratit_po_smisenem_importu(tmp_path):
    """Dokumentace chování: import založí nového hráče, doplní číslo hráči bez čísla, změní číslo a přidá fotky.
    Vrátit odebere jen nového hráče; čísla a fotky existujících zůstanou (a změna čísla už mohla odejít kolegům)."""
    _priprav()
    S.zaloz_z_importu([{"jmeno": "Jan Bez", "klub": "HC Test"}])
    sb = _kopie(tmp_path, {"34_jan_bez.jpg": "obama.jpg", "9_petr_stary.jpg": "biden.jpg", "novy_clovek.jpg": "obama2.jpg"})
    ui = _Ui()
    try:
        ui.otevri(sb)
        ui.pg.locator("#dlg .fpj-cz").check()
        ui.pg.click("#dlg .btn.pri")
        t = _cekej_toast(ui.pg, "Vrátit"); print("\ntoast:", t)
        ui.pg.click("#toast button")
        t2 = _cekej_toast(ui.pg, "odebraní"); print("po Vrátit:", t2)
    finally:
        ui.zavri()
    s = _soupiska(); db = Databaze()
    print("soupiska:", s, "fotky Jan Bez:", S.fotky_osoby("Jan Bez"), "Petr:", S.fotky_osoby("Petr Starý"))
    assert db.osoba("Novy Clovek") is None
    assert s.get("Jan Bez") == "34" and s.get("Petr Starý") == "9"          # zůstává (uživatel to z hlášky nepozná)
    assert len(S.fotky_osoby("Jan Bez")) == 1 and len(S.fotky_osoby("Petr Starý")) == 1
