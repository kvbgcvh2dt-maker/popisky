"""1.8.1: informace pro správce (novinky, části návodu) dostanou jen správci."""
import json
import pytest
from conftest import N
from popisky import server


def _role(monkeypatch, spravce):
    monkeypatch.setattr(server, "_jsem_spravce", lambda: spravce)


def test_novinky_pro_spravce_jen_spravcum(monkeypatch):
    _role(monkeypatch, False)
    vse = {h["verze"]: h for h in server._novinky_vse()}
    assert all("spravci" not in h for h in vse.values())
    assert "mobil" not in vse["1.8.0"]["poznamky"]["cs"].lower()
    assert not any("Statistiky pro správce" in h["poznamky"]["cs"] for h in vse.values())
    _role(monkeypatch, True)
    vse = {h["verze"]: h for h in server._novinky_vse()}
    # 2.8.0: technické podrobnosti pro správce jdou zvlášť (v okně sbalené pod „Technické podrobnosti“)
    assert "mobil" in vse["1.8.0"]["spravci"]["cs"].lower()
    assert any("Statistiky pro správce" in (h.get("spravci") or {}).get("cs", "") for h in vse.values())


def test_navod_cast_pro_spravce(monkeypatch):
    for j in ("cs", "en", "sk", "hu"):
        _role(monkeypatch, False)
        t = server.navod_text(j)
        assert "jen-spravci" not in t and "QR" not in t, j
        _role(monkeypatch, True)
        t = server.navod_text(j)
        assert "jen-spravci" not in t and "QR" in t, j


def test_kazda_verze_ma_aspon_spolecnou_nebo_spravcovskou_cast():
    d = json.loads((N.PROGRAM / "novinky.json").read_text(encoding="utf-8"))
    for h in d:
        assert any(str(v).strip() for v in h["poznamky"].values()) or h.get("spravci"), h["verze"]
