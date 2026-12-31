"""Po 3.0.0: Zrušit i Hotovo v Soupisce ze zápisu skončí nahoře na úvodu (dřív prázdno pod historií) a jména přečtená
z fotky bez háčků a čárek se doplní podle databáze i v souboru pro Photo Mechanic."""
import pytest
from conftest import N, DATA, osoba
from popisky import cizi_pismena as CP, server, sprava as S
from popisky.databaze import Databaze
from popisky.kody import import_kodu, nacti
from test_119_prestupy_ze_zapisu import _kluby, _navrh, _soupiska, _tym, _uloz
from test_128_cizi_pismena import _precti

ROL = "()=>document.querySelector('main').scrollTop"
UVOD = """()=>{const m=document.querySelector('main').getBoundingClientRect(), r=document.querySelector('#p-zapis .zp-hlava.zp-start').getBoundingClientRect();
  return r.height>0&&r.top>=m.top-1&&r.bottom<m.bottom&&!document.querySelector('main').style.paddingBottom}"""


@pytest.mark.parametrize("prohlizec", ["chromium", "webkit"])
def test_po_zavreni_soupisky_nahore(prohlizec):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    for d in range(1, 7):                                  # delší historie, ať se dá rolovat i na úvodu
        _uloz(_tym(f"HC Vzor {d}", "V", *[(str(i), f"Hráč{chr(97 + i % 26)}{chr(97 + d)} Vzorný{chr(97 + i // 26)}") for i in range(1, 31)]))
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = getattr(pw, prohlizec).launch(); pg = b.new_page(viewport={"width": 1190, "height": 700})
            chyby = []; pg.on("pageerror", lambda e: chyby.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(700)
            pg.click("nav a[data-p='zapis']"); pg.wait_for_selector("#zpHistorie [data-o]")
            for jak in ("zrusit", "zpet", "hotovo"):
                pg.locator("#zpHistorie [data-o]").last.click(); pg.wait_for_selector("#p-zapis.otevreno"); pg.wait_for_timeout(250)
                assert pg.evaluate(ROL) == 0               # otevření z historie začíná nahoře
                pg.evaluate("()=>{const m=document.querySelector('main'); m.scrollTop=m.scrollHeight}"); pg.wait_for_timeout(150)
                assert pg.evaluate(ROL) > 500
                if jak == "zrusit":
                    pg.click("#zpLista button[data-t=zp_zrusit]")
                elif jak == "zpet":
                    pg.evaluate("()=>document.querySelector('.zp-hlava.zp-detail button').click()")
                else:
                    pg.locator("#zpLista button.pri").click(); pg.locator("#dlg button.pri").click()
                pg.wait_for_selector("#p-zapis:not(.otevreno)"); pg.wait_for_timeout(500)
                assert pg.evaluate(ROL) == 0 and pg.evaluate(UVOD), jak
            assert not chyby
            b.close()
    finally:
        srv.shutdown()


Z_DATABAZE = [("1", "Matej Vzorovsky", "Matěj Vzorovský"), ("81", "Ondřej Vlkys", "Ondřej Vlkýs"), ("88", "Jakub Dobratil", "Jakub Dobrátil"),
              ("24", "Lukáš Kadet", "Lukáš Kadět"), ("29", "Oldřich Vazon", "Oldřich Vazoň"), ("48", "Tomás Cerny", "Tomáš Černý (Olomouc hokej)")]


def test_hacky_a_carky_podle_databaze(monkeypatch, tmp_path):
    _soupiska("HC Olomouc", "".join(f"{c};{d};\n" for c, _o, d in Z_DATABAZE), "U")
    spravne = [N.bez_rozliseni(d) for _c, _o, d in Z_DATABAZE]
    r = _precti(monkeypatch, *[(c, o) for c, o, _d in Z_DATABAZE])
    assert sorted(o["jmeno"] for o in r) == sorted(spravne) and not any(o.get("pozor") for o in r)
    tym = _tym("HC Olomouc", "U", *[(c, o) for c, o, _d in Z_DATABAZE])              # i soupiska z historie uložená dřív
    assert _navrh(tym) == []
    _uloz(tym, cil=tmp_path / "k.txt")
    assert sorted((tmp_path / "k.txt").read_text(encoding="utf-8").split("\n")[:-1]) == sorted(
        f"U{c}\t{N.bez_rozliseni(d)}" for c, _o, d in Z_DATABAZE)
    assert sorted(S._cti_soupisku("HC Olomouc")) == sorted((c, d, "") for c, _o, d in Z_DATABAZE)      # nic přepsaného ani navíc
    assert sorted(o["jmeno"] for o in nacti()["HC Olomouc"]["osoby"]) == sorted(d for _c, _o, d in Z_DATABAZE)


def _srovnej(jmeno, klub="HC Olomouc", cteni=False):
    t = [{"klub": klub, "lide": [{"jmeno": jmeno}]}]
    CP.srovnej_tymy(t, cteni=cteni)
    return t[0]["lide"][0]["jmeno"]


def test_hacky_se_jen_doplnuji():
    _soupiska("HC Olomouc", "1;Matej Kral;\n2;Jan Novák;\n3;Jan Novak;\n4;Petr Malý;\n")
    _soupiska("FK Jinde", "5;Karel Veselý;\n6;Ivan Horak;\n7;Petr Maly;\n")
    assert _srovnej("Matěj Král") == "Matěj Král"                      # správně přečtené nebo ručně opravené: neubírá se
    assert _srovnej("Jan Novak") == "Jan Novak"            # dva lidé v klubu: nerozhoduje se
    assert _srovnej("Petr Maly") == "Petr Malý"            # hráč klubu má přednost před jmenovcem odjinud
    assert _srovnej("Karel Vesely") == "Karel Veselý"      # člověk odjinud: háčky se jen doplní…
    assert _srovnej("Ivan Horák") == "Ivan Horák"          # …nikdy neuberou
    assert _srovnej("Nový Hrac") == "Nový Hrac"
    assert _srovnej("Karel Vesely\u0301") in ("Karel Vesely\u0301", "Karel Veselý")   # rozložená diakritika z Macu


ZAMENY = {"á": "àâäãă", "č": "ćĉç", "ď": ("d'", "d’", "đ"), "é": "ěèêë", "ě": "éèêë", "í": "ìîï", "ň": "ńñ", "ó": "òôö", "ř": "ŕ", "š": "śş",
          "ť": ("t'", "t’", "ţ"), "ú": "ůùûü", "ů": "úùûü", "ý": "ÿŷ", "ž": "źż"}


def test_cela_abeceda(monkeypatch):
    """Každé české písmeno se znaménkem, malé i velké: vynechané i spletené se při čtení opraví podle hráče klubu."""
    kr = {z: "Bcdfghjklmnprst"[i] for i, z in enumerate(ZAMENY)}            # každé písmeno má vlastního hráče (é × ě, ú × ů)
    jmena = {z: (f"Jan {kr[z]}a{z}ek", f"Jan {z.upper()}{kr[z].lower()}or") for z in ZAMENY}
    _soupiska("HC Olomouc", "".join(f"{i * 2 + n + 1};{j};\n" for i, dv in enumerate(jmena.values()) for n, j in enumerate(dv)))
    for z, spatne in ZAMENY.items():
        for s in (CP._zaklad(z), *spatne):
            assert _srovnej(f"Jan {kr[z]}a{s}ek", cteni=True) == jmena[z][0], (z, s)
            assert _srovnej(f"Jan {s.upper()}{kr[z].lower()}or", cteni=True) == jmena[z][1], (z, s)
    i = list(ZAMENY).index("ů") * 2 + 1
    assert [o["jmeno"] for o in _precti(monkeypatch, (str(i), f"Jan {kr['ů']}aúek"))] == [jmena["ů"][0]]      # celou cestou čtení zápisu


def test_spletene_znamenko_jen_kdyz_je_jasne():
    _soupiska("HC Olomouc", "1;Ivan Kovač;\n2;Petr Šíma;\n3;Petr Sima;\n4;Matej Kral;\n5;Ivan Šťastný;\n")
    _soupiska("FK Jinde", "6;Karel Růžek;\n")
    assert _srovnej("Ivan Kovać", cteni=True) == "Ivan Kovač"
    assert _srovnej("Ivan Kovać") == "Ivan Kovać"                      # uložení tabulky: ruční oprava platí
    assert _srovnej("Karel Rúžek", cteni=True) == "Karel Rúžek"        # člověk odjinud: jen doplnit chybějící
    assert _srovnej("Karel Ružek", cteni=True) == "Karel Růžek"
    assert _srovnej("Petr Síma", cteni=True) == "Petr Síma"            # dva možní v klubu: nerozhoduje se
    assert _srovnej("Matéj Král", cteni=True) == "Matéj Král"          # chudší jméno v databázi nic neubere
    assert _srovnej("Ivan Št'Astný") == "Ivan Šťastný"
    from popisky.zapis import _je_jmeno
    assert _je_jmeno("LET'") and _je_jmeno("ŠT'ASTNÝ") and _je_jmeno("O'Brien") and not _je_jmeno("Jan'") and not _je_jmeno("1'")
