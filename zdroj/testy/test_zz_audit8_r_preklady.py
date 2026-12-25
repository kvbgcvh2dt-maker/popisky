"""Audit 8 R: duplicitní klíče překladů a mrtvý kód po skládání oprav.
V JS objektu překladů vyhrává POZDĚJŠÍ klíč – karta Správa → Přestupy hráčů ukazovala nadpis a nápovědu
dialogu „Přestup hráče“ (pr_h, pr_hint byly dvakrát)."""
import ast
import collections
import re
from conftest import KOPIE


def _js_klice():
    h = (KOPIE / "program" / "ui" / "index.html").read_text(encoding="utf-8")
    return h, re.findall(r"^([A-Za-z_][A-Za-z0-9_]*):\[", h, re.M)


def test_js_preklady_bez_duplicit():
    _h, klice = _js_klice()
    dup = [k for k, n in collections.Counter(klice).items() if n > 1]
    assert not dup, dup


def test_karta_prestupu_ma_vlastni_nadpis():
    h, _k = _js_klice()
    m = re.search(r'id="kartaPrestupy"><h3 data-t="([a-z_]+)"', h)
    assert m
    radek = re.search(r"^" + m.group(1) + r':\["([^"]+)"', h, re.M)
    assert radek and radek.group(1) == "Přestupy hráčů", radek and radek.group(1)


def test_i18n_py_bez_duplicit():
    src = (KOPIE / "program" / "popisky" / "i18n.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Dict):
            ks = [k.value for k in node.keys if isinstance(k, ast.Constant)]
            dup = [k for k, n in collections.Counter(ks).items() if n > 1]
            assert not dup, dup


def test_mrtva_kontrola_zkratky_pryc():
    """_platna_zkratka (limit 20 znaků) se nikde nevolala – platí pm.cista_zkratka (jen písmena, max. 6)."""
    from popisky import server
    assert not hasattr(server, "_platna_zkratka")
