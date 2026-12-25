"""Audit 9 V: porovnání otisku tváře s galerií jedním násobením matice (místo smyčky přes všechny lidi).
Výsledek musí být stejný jako původní tvare.podobnost (stejní lidé, stejné pořadí, skóre ±1e-6)
a s galerií ~1300 lidí výrazně rychlejší."""
import time

import numpy as np
from popisky.tvare import podobnost
from popisky.zpracovani import Popisovac


def _galerie(rng, n=1300, d=128):
    g = {}
    for i in range(n):
        # většina lidí 1–3 fotky, někdo hodně (naučené tváře) – pokryje průměr 1, 2 i 3 nejlepších shod
        m = int(rng.integers(4, 60)) if i % 9 == 0 else int(rng.integers(1, 9))
        a = rng.normal(size=(m, d)).astype(np.float32)
        g[f"osoba {i:04d}"] = a / np.linalg.norm(a, axis=1, keepdims=True)
    return g


def _puvodni_rozpoznej(p, emb, prisneji=0.0):
    """Kopie rozpoznej_tvar z verze 2.8.7 (smyčka přes galerii)."""
    if not p.galerie:
        return None, None, 0.0
    skore = sorted(((podobnost(emb, g), k) for k, g in p.galerie.items()), reverse=True)
    platne = [(sk, k) for sk, k in skore if not (k in p.minus and float(np.max(p.minus[k] @ emb)) > sk)]
    if not platne:
        return None, None, skore[0][0]
    navic = p.n["NAVIC_MIMO_AKCI"]
    s1, k1 = max(platne, key=lambda x: x[0] - (0 if x[1] in p.v_akci else navic))
    s2 = max((sk for sk, k in platne if k != k1), default=-1)
    mimo = 0 if k1 in p.v_akci else navic
    mozna = p.n["MOZNA_SHODA"] + prisneji + mimo
    prah = p.n["JISTA_SHODA"] + mimo + prisneji
    if s1 >= prah and s1 - s2 >= p.n["ODSTUP"]:
        return k1, "jista", s1
    if s1 >= mozna:
        return k1, "mozna", s1
    return None, None, s1


def _popisovac(galerie):
    p = Popisovac.__new__(Popisovac)
    p.galerie = galerie
    p.minus = {}
    p.v_akci = set(list(galerie)[::3])
    p.n = {"NAVIC_MIMO_AKCI": 0.08, "MOZNA_SHODA": 0.45, "JISTA_SHODA": 0.55, "ODSTUP": 0.06}
    return p


def _dotazy(rng, g, n=200):
    klice = list(g)
    out = []
    for i in range(n):
        e = rng.normal(size=128).astype(np.float32)
        e /= np.linalg.norm(e)
        if i % 2 == 0:            # tvář podobná někomu z galerie (shoda „jistá“ i „možná“)
            z = g[klice[int(rng.integers(len(klice)))]][0]
            e = (z + (0.2 + 0.6 * rng.random()) * e).astype(np.float32)
            e /= np.linalg.norm(e)
        out.append(e)
    return out


def test_podobnosti_jako_puvodni_smycka():
    rng = np.random.default_rng(11)
    g = _galerie(rng)
    p = _popisovac(g)
    nejvic = 0.0
    for e in _dotazy(rng, g, 120):
        nove = p._podobnosti(e)
        stare = [podobnost(e, x) for x in g.values()]
        assert len(nove) == len(stare)
        nejvic = max(nejvic, max(abs(a - b) for a, b in zip(nove, stare)))
    assert nejvic < 1e-6, nejvic          # rozdíl jen v zaokrouhlení float32 (BLAS), ne ve výsledku


def test_rozpoznani_stejne_osoby_poradi_skore():
    rng = np.random.default_rng(12)
    g = _galerie(rng)
    p = _popisovac(g)
    klice = list(g)
    # „tohle není on“ u několika lidí – vyřazení kandidáta musí fungovat stejně
    for k in klice[:40]:
        p.minus[k] = g[k][:1] * 0.9 + 0.1 * rng.normal(size=(1, 128)).astype(np.float32)
    urovne = set()
    for i, e in enumerate(_dotazy(rng, g, 200)):
        pp = (0.0, 0.06, 0.12)[i % 3]
        a, b = p.rozpoznej_tvar(e, pp), _puvodni_rozpoznej(p, e, pp)
        assert a[0] == b[0] and a[1] == b[1], (i, a, b)
        assert abs(a[2] - b[2]) < 1e-6
        urovne.add(a[1])
    assert {"jista", "mozna", None} <= urovne, urovne        # test pokryl všechny tři výsledky


def test_index_galerie_po_zmene():
    rng = np.random.default_rng(13)
    g = _galerie(rng, 50)
    p = _popisovac(g)
    e = _dotazy(rng, g, 1)[0]
    p.rozpoznej_tvar(e)
    ix = p._gix
    p.rozpoznej_tvar(e)
    assert p._gix is ix                                       # stejná galerie = index se nestaví znovu
    nova = np.stack([e])                                      # nový člověk přesně s touto tváří
    p.galerie["novy clovek"] = nova
    assert p.rozpoznej_tvar(e)[0] == "novy clovek"
    p.galerie["novy clovek"] = -nova                          # vyměněné fotky u člověka
    assert p.rozpoznej_tvar(e)[0] != "novy clovek"
    p.galerie = {"jen on": nova}                              # celá galerie vyměněná (Kontrola, testy)
    assert p.rozpoznej_tvar(e)[0] == "jen on"
    p.galerie = {"jiny rozmer": np.ones((2, 64), np.float32)}  # otisky jiného modelu: jako dřív −1
    assert p._podobnosti(e) == [-1.0]


def test_porovnani_vykon():
    rng = np.random.default_rng(14)
    g = _galerie(rng)
    p = _popisovac(g)
    dotazy = _dotazy(rng, g, 60)
    p.rozpoznej_tvar(dotazy[0])
    t = time.perf_counter()
    for e in dotazy:
        p.rozpoznej_tvar(e)
    nove = time.perf_counter() - t
    t = time.perf_counter()
    for e in dotazy:
        _puvodni_rozpoznej(p, e)
    stare = time.perf_counter() - t
    print(f"porovnání s 1300 lidmi: {stare / len(dotazy) * 1000:.1f} ms -> {nove / len(dotazy) * 1000:.1f} ms "
          f"({stare / nove:.1f}×)")
    assert stare / nove >= 2.5, (stare, nove)
