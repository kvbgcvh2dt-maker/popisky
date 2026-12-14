"""Měření rychlosti a paměti: vytvoř 45Mpx fotky do /tmp/bench (viz VYVOJ.md) a spusť python3 mereni_vykonu.py."""
import sys, time, shutil, resource, threading, os
sys.path.insert(0, "/home/claude/testy")
import conftest
from conftest import N, DATA, osoba, akce
from popisky.zpracovani import Popisovac
import psutil
pr = psutil.Process()
N.vytvor_slozky()
for f in ("obama.jpg","biden.jpg"): pass
osoba("Barack Obama", "Politici", DATA / "obama.jpg"); osoba("Joe Biden", "Politici", DATA / "biden.jpg")
a = akce("Bench", popisek="Akce, %DATUM%. [[Na snímku %JMENA%.]]", format_jmena="{jmeno}")
for f in sorted(os.listdir("/tmp/bench")):
    if f.endswith(".jpg"): shutil.copy(f"/tmp/bench/{f}", N.VSTUP / f)
peak=[0]; stop=[False]
def hlid():
    while not stop[0]:
        peak[0]=max(peak[0], pr.memory_info().rss); time.sleep(0.05)
threading.Thread(target=hlid,daemon=True).start()
t0=time.time(); rss0=pr.memory_info().rss
p = Popisovac(a, hlaseni=lambda *a: None, na_miste=True)
t1=time.time(); print(f"načtení modelů {t1-t0:.2f}s, RSS {pr.memory_info().rss/1e6:.0f} MB (start {rss0/1e6:.0f})")
cpu0=pr.cpu_times()
for f in sorted(N.VSTUP.glob("*.jpg")):
    t=time.time(); r=p.zpracuj(f); print(f.name, f"{time.time()-t:.2f}s", r.get("jmena"))
cpu1=pr.cpu_times(); p.zavri()
stop[0]=True; time.sleep(0.1)
print(f"celkem {time.time()-t1:.1f}s, CPU {cpu1.user-cpu0.user+cpu1.system-cpu0.system:.1f}s, špička RSS {peak[0]/1e6:.0f} MB, vlákna {pr.num_threads()}")
