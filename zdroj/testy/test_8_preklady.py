"""Úplnost a správnost překladů (cs, en, sk, hu) v programu i v okně aplikace."""
import ast, json, re
from pathlib import Path
from conftest import KOPIE
from popisky import i18n

SRC = KOPIE / "program" / "popisky"


def sablony_v_kodu():
    out = []
    for f in SRC.glob("*.py"):
        for uzel in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(uzel, ast.Call) and getattr(uzel.func, "id", None) == "_" and uzel.args \
                    and isinstance(uzel.args[0], ast.Constant):
                out.append((f.name, uzel.args[0].value, sorted(k.arg for k in uzel.keywords)))
    return out


def test_kazde_hlaseni_ma_preklad_a_sedi_promenne():
    chybi, spatne = [], []
    for soubor, s, kw in sablony_v_kodu():
        if s not in i18n._T:
            chybi.append(f"{soubor}: {s}")
            continue
        cs = set(re.findall(r"{(\w+)}", s))
        if cs != set(kw):
            spatne.append(f"{soubor}: {s} – volání má {kw}")
        for j, preklad in zip(("en", "sk", "hu"), i18n._T[s]):
            if set(re.findall(r"{(\w+)}", preklad)) != cs:
                spatne.append(f"{j}: {preklad}")
    assert not chybi, chybi
    assert not spatne, spatne


def test_preklady_se_opravdu_pouziji():
    for j, ocek in (("en", "Enter a name."), ("sk", "Zadaj meno."), ("hu", "Add meg a nevet."), ("cs", "Zadej jméno.")):
        i18n.nastav_jazyk(j)
        assert i18n._("Zadej jméno.") == ocek
    i18n.nastav_jazyk("cs")


def nacti_ui_slovnik():
    html = (KOPIE / "program" / "ui" / "index.html").read_text(encoding="utf-8")
    blok = html[html.index("const L={") + len("const L="): html.index("};\nconst FMT") + 1]
    js = re.sub(r",\s*}$", "}", re.sub(r"^(\w+):", r'"\1":', blok, flags=re.M))
    return html, json.loads(js)


def test_ui_slovnik_kompletni():
    html, L = nacti_ui_slovnik()
    for k, v in L.items():
        assert len(v) == 4 and all(isinstance(x, str) and x.strip() for x in v), k
        promenne = [set(re.findall(r"{(\w+)}", x)) for x in v]
        assert all(p == promenne[0] for p in promenne), k
        tagy = [sorted(re.findall(r"</?(\w+)", x)) for x in v]
        assert all(t == tagy[0] for t in tagy), f"{k}: HTML značky se liší mezi jazyky"
    pouzite = set(re.findall(r'data-t[pt]?="(\w+)"', html)) | set(re.findall(r'\bt\("(\w+)"[,)]', html))
    pouzite |= {f"typ_{t}" for t in ("detektor", "tvare", "cisla")}                     # skládané klíče
    pouzite |= {f"{s}_{c}" for s in ("s1", "s2", "s3", "s4", "s5", "s6") for c in ("t", "p")}
    pouzite |= {f"c{i}" for i in range(1, 14)}
    assert not (pouzite - set(L)), f"chybí klíče: {pouzite - set(L)}"
    assert len(set(L)) == len(L)
