"""1.8.13: ukazatel synchronizace v bočním panelu – točí se, když synchronizace běží; po doběhnutí zeleně ✓."""
import time
from conftest import N
from popisky import server, synchronizace as S


def test_ukazatel_synchronizace(monkeypatch):
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO", "ano")
    monkeypatch.setattr(S, "nastaveno", lambda: True)
    stav = {"posledni": 1000.0}
    monkeypatch.setattr(S, "nacti_stav", lambda: dict(stav))
    srv, port = server.spust_server(0)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
            pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(2200)
            assert "bezi" not in pg.get_attribute("#syncMini", "class")
            server.SYNC.bezi = True
            pg.wait_for_timeout(5600)
            assert "bezi" in pg.get_attribute("#syncMini", "class") and "Synchronizuji" in pg.inner_text("#syncMini")
            server.SYNC.bezi = False; stav["posledni"] = time.time()
            pg.wait_for_timeout(1600)
            assert "hotovo" in pg.get_attribute("#syncMini", "class") and "právě teď" in pg.inner_text("#syncMini")
            b.close()
    finally:
        server.SYNC.bezi = False
        srv.shutdown()


def test_skript_okna_je_bez_syntakticke_chyby(tmp_path):
    import re, shutil, subprocess
    import pytest
    if not shutil.which("node"):
        pytest.skip("bez node")
    s = (N.PROGRAM / "ui" / "index.html").read_text(encoding="utf-8")
    js = tmp_path / "a.js"
    js.write_text("\n".join(re.findall(r"<script>(.*?)</script>", s, re.S)), encoding="utf-8")
    r = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
