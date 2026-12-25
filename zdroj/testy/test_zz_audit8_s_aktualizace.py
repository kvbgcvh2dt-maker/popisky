"""Audit 8 S (24. 12. 2026): odolnost aktualizací – posunuté hodiny, kopie nové verze přerušená plným diskem,
výměna programu ve spouštěči, která selže."""
import os, shutil, subprocess, time
import pytest
from conftest import N, KOPIE
from popisky import aktualizace as A
from test_13_modely_aktualizace import vydavatel, priprav_koren, spust  # noqa: F401  (fixture)


def test_hodiny_v_budoucnu_nezablokuji_aktualizace(monkeypatch, tmp_path):
    """Poslední kontrola „za rok“ (hodiny byly posunuté) – aktualizace by se jinak rok nehledaly."""
    N.nastav_hodnotu("AKTUALIZACE_URL", str(tmp_path / "manifest.json"))
    A.uloz_stav({"posledni_kontrola": time.time() + 365 * 86400})
    volano = []
    monkeypatch.setattr(A, "nainstaluj_vse", lambda **k: volano.append(k) or {})
    A.automaticky()
    assert volano
    s = A.zkontroluj()                                  # kontrola bez vynucení taky proběhne
    assert s.get("posledni_kontrola", 0) <= time.time() + 1


def test_prerusena_kopie_nove_verze_se_nenasadi(vydavatel, monkeypatch):
    """Plný disk uprostřed kopírování nové verze do program_nova: spouštěč by podle app.py a verze.txt
    nasadil neúplný program. Rozdělaná kopie nesmí zůstat a chyba se jen zapíše."""
    prog = vydavatel.tmp / "program"
    shutil.copytree(KOPIE / "program", prog, ignore=shutil.ignore_patterns("__pycache__"))
    (prog / "verze.txt").write_text("9.0.0")
    manifest = vydavatel(program=str(prog))
    N.nastav_hodnotu("AKTUALIZACE_URL", str(manifest))
    puvodni = shutil.copytree

    def kopie(a, b):
        if "/ui/" in str(a):
            raise OSError(28, "No space left on device")
        return shutil.copy2(a, b)

    def plny_disk(src, dst, symlinks=False, ignore=None, *_zbytek, **k):
        k.pop("copy_function", None)
        return puvodni(src, dst, symlinks, ignore, kopie, **k)
    monkeypatch.setattr(A.shutil, "copytree", plny_disk)
    s = A.nainstaluj_vse()
    assert s["posledni_instalace"]["chyby"] and not s["posledni_instalace"]["aplikace"]
    assert not (A.NOVA / "verze.txt").exists() and not (A.NOVA / "app.py").exists()
    assert not any(p.name.startswith("program_nova") for p in N.KOREN.iterdir())
    monkeypatch.setattr(A.shutil, "copytree", puvodni)
    s = A.nainstaluj_vse()                              # příště (s místem na disku) se připraví celá
    assert s["posledni_instalace"]["aplikace"] == "9.0.0" and (A.NOVA / "ui" / "index.html").exists()
    shutil.rmtree(A.NOVA)


def test_spoustec_vrati_program_kdyz_vymena_selze(tmp_path):
    """Druhý krok výměny (program_nova → program) selže: dřív nezůstal žádný program a nespustilo se nic."""
    k, env = priprav_koren(tmp_path, nova=("1.1.0", True))
    falesny = tmp_path / "bin" / "mv"
    falesny.write_text('#!/bin/bash\nif [[ "$1" == *program_nova ]]; then exit 1; fi\nexec /bin/mv "$@"\n')
    falesny.chmod(0o755)
    assert spust(k, env) == 0
    assert (k / "program" / "verze.txt").read_text() == "1.0.0" and (k / "bezi.txt").read_text() == "1.0.0"
    assert not (k / "program" / ".nova_verze").exists()
