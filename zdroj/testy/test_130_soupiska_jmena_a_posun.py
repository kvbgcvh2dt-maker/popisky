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


Z_DATABAZE = [("1", "Matej Machovsky", "Matěj Machovský"), ("81", "Ondřej Matys", "Ondřej Matýs"), ("88", "Jakub Navratil", "Jakub Navrátil"),
              ("24", "Lukáš Andel", "Lukáš Anděl"), ("29", "Oldřich Cichon", "Oldřich Cichoň"), ("48", "Tomás Cerny", "Tomáš Černý (Olomouc hokej)")]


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


def _srovnej(jmeno, klub="HC Olomouc"):
    t = [{"klub": klub, "lide": [{"jmeno": jmeno}]}]
    CP.srovnej_tymy(t)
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
