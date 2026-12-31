"""Srovnání nakloněné nebo zešikma vyfocené soupisky.

Rozbor zápisu počítá s vodorovnými řádky a svislými sloupci. Tady se z poloh přečtených slov (bez dalšího čtení fotky) najde,
kam se sbíhají řádky a sloupce, a slova se přepočítají na rovný list. Stejná matice M srovná i fotku pro výřezy.

Řádky tvoří svazek přímek: přímka, která uprostřed šířky (x = 0,5) prochází výškou v, má sklon a + b·(v − 0,5). U natočeného
listu je b = 0, u perspektivy ne. Sloupce totéž s prohozenými osami. Všechny souřadnice jsou 0–1 jako ve slovech."""
import numpy as np


def _svazek(x, y, a, b):
    """Výška, ve které řádek jdoucí bodem (x, y) protne střed šířky."""
    u = x - 0.5
    return 0.5 + (y - 0.5 - u * a) / (1 + u * b)


def _hledej(x, y, tol, dosah, kand_a, kand_b):
    """(a, b), při kterých leží nejvíc blízkých dvojic bodů na společné přímce svazku."""
    i, j = np.nonzero((x[None, :] - x[:, None] > 0.004) & (x[None, :] - x[:, None] < dosah))
    sklon = np.abs((y[j] - y[i]) / (x[j] - x[i]))
    dost = sklon < np.abs(kand_a).max() + np.abs(kand_b).max() / 2 + 3 * tol / (x[j] - x[i])
    i, j = i[dost], j[dost]
    if len(i) > 30000:                                                # ochrana před hustým dokumentem
        krok = len(i) // 30000 + 1
        i, j = i[::krok], j[::krok]
    nej = (-1.0, 0.0, 0.0)
    for b in kand_b:
        for a in kand_a:
            v = _svazek(x, y, a, b)
            s = float(np.exp(-((v[i] - v[j]) / tol) ** 2).sum())
            if s > nej[0]:
                nej = (s, float(a), float(b))
    return nej


def _jemne(x, y, tol, a, b):
    """Dvojí zpřesnění na delší vzdálenost, i s perspektivou."""
    _s, a, b = _hledej(x, y, tol, 0.25, a + np.linspace(-0.05, 0.05, 11), b + np.linspace(-0.5, 0.5, 11))
    return _hledej(x, y, tol * 0.7, 0.5, a + np.linspace(-0.01, 0.01, 7), b + np.linspace(-0.06, 0.06, 7))


def _prusecik(rada, sloupec, v, u):
    """Průsečík řádku (uprostřed ve výšce v) a sloupce (uprostřed v šířce u)."""
    m, n = rada[0] + rada[1] * (v - 0.5), sloupec[0] + sloupec[1] * (u - 0.5)
    y = (v + m * (u - 0.5 - 0.5 * n)) / (1 - m * n)                   # y = v + m(x − ½), x = u + n(y − ½)
    return u + n * (y - 0.5), y


def bod(M, x, y):
    q = M @ np.array([x, y, 1.0])
    return q[0] / q[2], q[1] / q[2]


def matice(slova):
    """Matice 3×3 (souřadnice fotky 0–1 -> rovný list 0–1), nebo None, když je list rovný nebo se sklon nedá poznat."""
    import cv2
    if len(slova) < 40:
        return None
    x0, x1, y0, y1 = (np.array([s[k] for s in slova]) for k in ("x0", "x1", "y0", "y1"))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    vh = max(0.003, float(np.percentile(y1 - y0, 25)))                # krátká slova: naklonění jejich rámeček nezvětší
    rovne = [s["sklon"] for s in slova if s.get("sklon") is not None and s["x1"] - s["x0"] > 0.03]
    stred = float(np.median(rovne)) if len(rovne) >= 15 else 0.0
    zacatky = [_hledej(cx, cy, vh * 0.35, 0.12, np.arange(-0.6, 0.601, 0.015), np.array([0.0]))[1]]
    if abs(stred - zacatky[0]) > 0.03 and stred:                      # Vision zná i směr řádku; rozhodne, co sedí líp
        zacatky.append(stred)
    _s, a, b = max(_jemne(cx, cy, vh * 0.3, z, 0.0) for z in zacatky)
    # sloupce: levé okraje slov pod sebou (levý konec střední čáry nakloněného slova)
    ly = cy - (a + b * (cy - 0.5)) * (x1 - x0) / 2
    tol = max(0.002, vh * 0.35)
    _s, c, d = _hledej(ly, x0, tol, 0.12, np.arange(-0.75, 0.751, 0.02), np.array([0.0]))
    _s, c, d = _jemne(ly, x0, tol, c, d)
    if max(abs(a) + abs(b) / 2, abs(c) + abs(d) / 2) < 0.012:
        return None
    zdroj = np.float32([_prusecik((a, b), (c, d), v, u) for v, u in ((0, 0), (0, 1), (1, 1), (1, 0))])
    M = cv2.getPerspectiveTransform(zdroj, np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])).astype(float)
    # celý text do stránky, ať vzdálenosti odpovídají fotce celého listu
    body = [bod(M, x, y) for x, y in zip(np.r_[x0, x1], np.r_[cy, cy])]
    jmen = [(M @ np.array([x, y, 1.0]))[2] for x, y in zip(cx, cy)]
    if min(jmen) <= 0.2 or not np.isfinite(body).all():
        return None
    (l, t), (r, s) = np.min(body, 0), np.max(body, 0)
    return np.array([[0.94 / (r - l), 0, 0.03 - 0.94 * l / (r - l)], [0, 0.94 / (s - t), 0.03 - 0.94 * t / (s - t)], [0, 0, 1]]) @ M


def sikmo(M):
    """Největší sklon řádku na okrajích fotky (0,1 = asi 6°)."""
    zpet = np.linalg.inv(M)
    konce = [(bod(zpet, 0.05, v), bod(zpet, 0.95, v)) for v in (0.05, 0.95)]
    return max(abs((q[1] - p[1]) / (q[0] - p[0])) if abs(q[0] - p[0]) > 1e-6 else 9.0 for p, q in konce)


def srovnej(slova, M):
    """Slova přepočítaná na rovný list. Rámeček nakloněného slova je vyšší než text, počítá se proto s jeho střední čarou."""
    zpet = np.linalg.inv(M)
    out = []
    for s in slova:
        cx, cy, sirka = (s["x0"] + s["x1"]) / 2, (s["y0"] + s["y1"]) / 2, s["x1"] - s["x0"]
        u, v = bod(M, cx, cy)
        p, q = bod(zpet, u - 0.01, v), bod(zpet, u + 0.01, v)
        m = (q[1] - p[1]) / (q[0] - p[0]) if abs(q[0] - p[0]) > 1e-9 else 0.0
        p, q = bod(zpet, u, v - 0.01), bod(zpet, u, v + 0.01)
        n = (q[0] - p[0]) / (q[1] - p[1]) if abs(q[1] - p[1]) > 1e-9 else 0.0
        ram, dil = s["y1"] - s["y0"], max(0.3, 1 - abs(m * n))        # rámeček = text + přesah z naklonění v obou směrech
        sirka, vyska = max((sirka - abs(n) * ram) / dil, 0.25 * sirka), max((ram - abs(m) * sirka) / dil, 0.25 * ram)
        l, r = bod(M, cx - sirka / 2, cy - m * sirka / 2), bod(M, cx + sirka / 2, cy + m * sirka / 2)
        h, d = bod(M, cx, cy - vyska / 2), bod(M, cx, cy + vyska / 2)
        out.append(dict(s, x0=l[0], x1=max(r[0], l[0] + 1e-4), y0=v - (d[1] - h[1]) / 2, y1=v + (d[1] - h[1]) / 2))
        out[-1].pop("sklon", None)
    return out


def srovnej_fotku(img, M):
    """Fotka srovnaná stejnou maticí jako slova, v podobné velikosti."""
    import cv2
    H, W = img.shape[:2]
    rohy = np.array([bod(np.linalg.inv(M), x, y) for x, y in ((0.03, 0.03), (0.97, 0.03), (0.97, 0.97), (0.03, 0.97))]) * [W, H]
    delka = lambda i, j: float(np.linalg.norm(rohy[i] - rohy[j])) / 0.94
    w, h = max(delka(0, 1), delka(3, 2)), max(delka(0, 3), delka(1, 2))
    k = min(1.0, 5000 / max(w, h, 1))
    w, h = max(1, round(w * k)), max(1, round(h * k))
    return cv2.warpPerspective(img, np.diag([w, h, 1.0]) @ M @ np.diag([1 / W, 1 / H, 1.0]), (w, h), flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_REPLICATE)
