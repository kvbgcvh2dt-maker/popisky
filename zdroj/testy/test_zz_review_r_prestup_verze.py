"""Review R (2.8.4): přestup s novým polem z_cislo a kolega se starší verzí (2.8.3).

2.8.3 při přijetí přestupu uloží jen pole id, jmeno, z, do, cislo, sport, kdo, kdy (z_cislo zahodí) a jeho
_samooprava pak soubor v repozitáři „opraví“ na svou verzi bez z_cislo. 2.8.4 vidí v repozitáři jiný obsah
než má u sebe a nahraje ho zpět s z_cislo – a tak pořád dokola (každá synchronizace = nové nahrání)."""
import json

from conftest import N
from popisky import synchronizace as Y, prestupy as PR


def test_prestup_s_z_cislo_se_neprepisuje_dokola_se_starsi_verzi():
    d = {"id": "0123456789abcdef", "jmeno": "Jan Novák", "z": "HC Domácí", "do": "HC Hosté", "cislo": "17",
         "sport": "Hokej", "kdo": "Lukáš", "z_cislo": "12", "kdy": "2026-12-20T10:00:00"}
    with Y.STAV_ZAMEK:
        s = Y.nacti_stav()
        s["prestupy"] = {d["id"]: dict(d)}
        s["k_odeslani"] = {}
        Y._uloz_stav(s)
    # repozitář po samoopravě kolegy s 2.8.3: stejný záznam bez z_cislo
    stary = {k: d[k] for k in ("id", "jmeno", "z", "do", "cislo", "sport", "kdo", "kdy")}
    obsah = json.dumps(stary, ensure_ascii=False).encode("utf-8")
    soubory = {PR.cesta(d): {"sha": Y._git_sha(obsah), "obsah": stary}}
    Y._samooprava(soubory, lambda e: e["obsah"])
    fronta = Y.nacti_stav().get("k_odeslani", {})
    assert PR.cesta(d) not in fronta, "2.8.4 přepisuje přestup v repozitáři zpět (s 2.8.3 kolegou dokola)"
