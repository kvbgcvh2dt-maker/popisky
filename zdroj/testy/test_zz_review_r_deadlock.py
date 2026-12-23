"""Review R (2.8.4): pořadí zámků STAV_ZAMEK × ZAMEK_DB.

synchronizace._sprava_faze (vlákno synchronizace na pozadí):
    with STAV_ZAMEK:
        if O.zpracuj_z_repa(...):          # uvnitř O.proved   -> pod_zamkem -> ZAMEK_DB
            O.konvergence()                #                     pod_zamkem -> ZAMEK_DB
=> pořadí STAV_ZAMEK -> ZAMEK_DB

Kdekoli jinde (server do_POST /api/sprava drží ZAMEK_DB a volá O.zaznamenej / PR.zaznamenej,
prestupy.proved je obalený a uvnitř volá _proveden -> _zamek()):
=> pořadí ZAMEK_DB -> STAV_ZAMEK

Dvě vlákna s opačným pořadím = zablokovaná aplikace (okno se už nikdy neuloží, synchronizace stojí).
POZOR: test po selhání nechá oba zámky navždy zamčené – pouštěj tento soubor samostatně.
"""
import threading
import time

from conftest import N
from popisky import synchronizace as Y, opravy as O, prestupy as PR, sprava as S


def test_synchronizace_a_okno_se_nezablokuji():
    # hráč, který už je v cílovém klubu -> PR.proved dojde až k _proveden (STAV_ZAMEK)
    S.vytvor_klub("HC Domácí")
    S.uloz_osobu(None, {"jmeno": "Jan Novák", "skupina": "Hokej", "klub": "HC Domácí", "cislo": "17"})
    d = {"id": "abcd1234abcd1234", "jmeno": "Jan Novák", "z": "HC Hosté", "do": "HC Domácí", "cislo": "",
         "sport": "", "kdo": "Petr", "kdy": "2026-12-01T10:00:00"}

    drzim_stav = threading.Event()
    hotovo = {"sync": False, "okno": False}

    def synchronizace():                       # přesně jako synchronizace.py ř. 409–411
        with Y.STAV_ZAMEK:
            drzim_stav.set()
            time.sleep(0.5)                    # mezitím okno vezme ZAMEK_DB
            O.konvergence()                    # pod_zamkem -> čeká na ZAMEK_DB
        hotovo["sync"] = True

    def okno():                                # zápis z okna / přestup (obalená funkce = drží ZAMEK_DB)
        drzim_stav.wait(5)
        PR.proved(d)                           # ZAMEK_DB -> _proveden -> STAV_ZAMEK
        hotovo["okno"] = True

    a = threading.Thread(target=synchronizace, daemon=True)
    b = threading.Thread(target=okno, daemon=True)
    a.start(); b.start()
    a.join(8); b.join(8)
    assert hotovo == {"sync": True, "okno": True}, f"ZABLOKOVÁNO (deadlock): {hotovo}"


def test_server_zapis_a_synchronizace_se_nezablokuji():
    """Stejné, ale okno = přesně to, co dělá server: do_POST /api/sprava drží N.ZAMEK_DB a zaznamenává opravu
    (O.zaznamenej / PR.zaznamenej berou STAV_ZAMEK)."""
    drzim_stav = threading.Event()
    hotovo = {"sync": False, "okno": False}

    def synchronizace():
        with Y.STAV_ZAMEK:
            drzim_stav.set()
            time.sleep(0.5)
            O.konvergence()
        hotovo["sync"] = True

    def okno():
        drzim_stav.wait(5)
        with N.ZAMEK_DB:                       # server.py do_POST, cesta z ZAPISY_DB
            with O._zamek():                   # O.zaznamenej -> with _zamek()
                pass
        hotovo["okno"] = True

    a = threading.Thread(target=synchronizace, daemon=True)
    b = threading.Thread(target=okno, daemon=True)
    a.start(); b.start()
    a.join(8); b.join(8)
    assert hotovo == {"sync": True, "okno": True}, f"ZABLOKOVÁNO (deadlock): {hotovo}"
