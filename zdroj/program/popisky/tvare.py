"""Hledání a rozpoznávání tváří – používá aktivní modely z registru (modely.py)."""
import hashlib
import json
import os
from pathlib import Path

import cv2
import numpy as np

from . import modely as M

# podpis kódu detekce a zarovnání: po aktualizaci programu (jiný tvare.py / modely.py) neplatí mezipaměť tváří fotek
_KOD = hashlib.sha1(b"".join(Path(f).read_bytes() for f in (__file__, M.__file__)), usedforsecurity=False).hexdigest()[:12]


class TvarovyModel:
    def __init__(self, detektor_id=None, tvare_id=None):
        vse = M.seznam()
        md = vse.get(detektor_id) if detektor_id else M.aktivni("detektor")
        mt = vse.get(tvare_id) if tvare_id else M.aktivni("tvare")
        if md is None or mt is None:
            raise RuntimeError("Chybí model pro tváře – spusť znovu Instalaci.")
        self.detektor = M.Detektor(md)
        self.rozpoznavac = M.Rozpoznavac(mt)
        self.id = mt["id"]                 # otisky jsou platné jen pro tenhle model
        self.prahy = M.prahy(mt)

    # Detektor (YuNet) spolehlivě najde tváře zhruba do 300 px. Na 45 Mpx fotce z dlouhého objektivu
    # bývá obličej přes půl snímku – na velké mapě ho nenajde vůbec a místo něj „najde“ třeba logo.
    # Proto se hledá ve více měřítkách: velké (malé tváře ve skupině) i malé (obličej přes celý snímek).
    MERITKA = (2000, 960, 480)

    def _detekce(self, img, max_strana):
        """Všechny kandidáty ze všech měřítek v souřadnicích img: [pole 15 čísel YuNetu]."""
        h, w = img.shape[:2]
        vse = []
        merit = sorted({min(max_strana, m) for m in self.MERITKA} | {min(max_strana, max(h, w))}, reverse=True)
        for m in merit:
            s = min(1.0, m / max(h, w))
            if s < 1 and m < 200:
                continue
            male = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
            for f in self.detektor.detect(male):
                f = np.asarray(f, np.float32).copy()
                f[:14] /= s
                vse.append(f)
        return vse

    @staticmethod
    def _rozumna(f):
        """Kontrola tvaru: oči nad nosem, nos nad pusou, body uvnitř rámečku – vyřadí loga, uši, vzory."""
        x, y, w, h = f[:4]
        if w < 12 or h < 12 or w > 2.2 * h or h > 2.5 * w:
            return False
        body = f[4:14].reshape(5, 2)                   # pravé oko, levé oko, nos, pravý a levý koutek úst
        rx, ry = x - 0.25 * w, y - 0.25 * h
        if not all(rx <= px <= x + 1.25 * w and ry <= py <= y + 1.25 * h for px, py in body):
            return False
        oci_y = (body[0][1] + body[1][1]) / 2
        usta_y = (body[3][1] + body[4][1]) / 2
        if not (oci_y < body[2][1] + 0.05 * h and body[2][1] < usta_y + 0.05 * h and oci_y < usta_y):
            return False
        return (usta_y - oci_y) > 0.12 * h               # oči a ústa nesmí splývat (typické pro falešné nálezy)

    @staticmethod
    def _sluc(kandidati, min_skore):
        """Jeden obličej = jeden nález: překrývající se nálezy (i ucho vedle obličeje) se sloučí, vyhraje lepší."""
        dobre = [f for f in kandidati if f[14] >= min_skore and TvarovyModel._rozumna(f)]
        dobre.sort(key=lambda f: -float(f[14]) * (1 + 0.15 * min(1.0, f[2] * f[3] / 1e5)))
        vybrane = []
        for f in dobre:
            x, y, w, h = f[:4]
            ok = True
            for g in vybrane:
                gx, gy, gw, gh = g[:4]
                ix = max(0.0, min(x + w, gx + gw) - max(x, gx))
                iy = max(0.0, min(y + h, gy + gh) - max(y, gy))
                prunik = ix * iy
                mensi = min(w * h, gw * gh)
                # stejná hlava: velký překryv, nebo menší nález leží těsně u většího (ucho, brada…)
                cx, cy = x + w / 2, y + h / 2
                u_hlavy = (prunik > 0.08 * mensi and w * h < 0.8 * gw * gh
                           and gx - 0.35 * gw <= cx <= gx + 1.35 * gw and gy - 0.2 * gh <= cy <= gy + 1.2 * gh)
                if prunik > 0.35 * mensi or u_hlavy:
                    ok = False
                    break
            if ok:
                vybrane.append(f)
        return vybrane

    OVERIT_POD = 0.86      # nálezy se slabším skóre se ověří znovu ve výřezu (ucho, ruka, logo neprojdou)

    def _overeno(self, img, f):
        """Druhý pohled: výřez kolem nálezu (tvář ~ 40 % výřezu) projde detektorem znovu. Skutečná tvář se najde
        na stejném místě, ucho, ruka nebo logo na dresu většinou ne."""
        x, y, w, h = (float(v) for v in f[:4])
        H, W = img.shape[:2]
        cx, cy, S = x + w / 2, y + h / 2, max(w, h) * 2.5
        x0, y0 = int(max(0, cx - S / 2)), int(max(0, cy - S / 2))
        x1, y1 = int(min(W, cx + S / 2)), int(min(H, cy + S / 2))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return True
        vyrez = img[y0:y1, x0:x1]
        k = 300 / max(vyrez.shape[:2])
        vyrez = cv2.resize(vyrez, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
        for g in self.detektor.detect(vyrez):
            gx, gy, gw, gh = g[0] / k + x0, g[1] / k + y0, g[2] / k, g[3] / k
            ix = max(0.0, min(x + w, gx + gw) - max(x, gx))
            iy = max(0.0, min(y + h, gy + gh) - max(y, gy))
            if ix * iy / (w * h + gw * gh - ix * iy) > 0.4 and self._rozumna(np.asarray(g, np.float32)):
                return True
        return False

    ZPRESNIT_POD = 100     # px: menší tváře dostanou druhý, přesnější pohled (body očí, nosu, úst)
    ZPRESNIT_CIL = 160     # velikost tváře ve výřezu pro druhý pohled
    NAROVNAT_OD = 20       # ° náklonu hlavy, od kterého se výřez pro druhý pohled narovná

    def _druhy_pohled(self, img, f):
        """Výřez kolem nálezu (tvář ~160 px, narovnaná podle očí) projde detektorem znovu.
        -> (ověřeno, zpřesněný řádek). Skutečná tvář se najde na stejném místě (ucho, ruka, logo na dresu ne)
        a body obličeje z většího výřezu jsou přesnější – malé a nakloněné tváře se pak lépe zarovnají
        (změřeno: tvář 40 px podobnost téže fotky 0,76 -> 0,90, 28 px 0,63 -> 0,84)."""
        x, y, w, h = (float(v) for v in f[:4])
        lm = np.asarray(f[4:14], np.float32).reshape(5, 2)
        uhel = float(np.degrees(np.arctan2(lm[1, 1] - lm[0, 1], lm[1, 0] - lm[0, 0])))
        uhel = uhel if abs(uhel) >= self.NAROVNAT_OD else 0.0
        k = float(np.clip(self.ZPRESNIT_CIL / max(w, h, 1.0), 0.25, 4.0))
        S = int(max(w, h) * 2.5 * k)
        if S < 16:
            return True, f
        cx, cy = x + w / 2, y + h / 2
        A = cv2.getRotationMatrix2D((cx, cy), uhel, k)
        A[0, 2] += S / 2 - cx
        A[1, 2] += S / 2 - cy
        v = cv2.warpAffine(img, A, (S, S), flags=cv2.INTER_LINEAR if k > 1 else cv2.INTER_AREA,
                           borderMode=cv2.BORDER_CONSTANT)
        Ai = cv2.invertAffineTransform(A)
        nej, nej_iou = None, 0.4
        for g in self.detektor.detect(v):
            g = np.asarray(g, np.float32)
            gc = Ai @ np.array([g[0] + g[2] / 2, g[1] + g[3] / 2, 1.0])
            gw, gh = g[2] / k, g[3] / k
            gx, gy = gc[0] - gw / 2, gc[1] - gh / 2
            ix = max(0.0, min(x + w, gx + gw) - max(x, gx))
            iy = max(0.0, min(y + h, gy + gh) - max(y, gy))
            iou = ix * iy / (w * h + gw * gh - ix * iy)
            if iou > nej_iou and self._rozumna(g):
                nej, nej_iou = g, iou
        if nej is None:
            return False, f
        out = np.asarray(f, np.float32).copy()
        out[4:14] = (np.c_[nej[4:14].reshape(5, 2), np.ones(5)] @ Ai.T).flatten()
        return True, out

    def najdi(self, img, max_strana=2000, s_vyrezem=False, bez_otisku=False):
        """Seznam tváří: dict(box=(x,y,w,h), skore, emb[, vyrez 112×112]) v souřadnicích img.
        bez_otisku=True: otisk se dopočítá až dopln_otisk (u publika stačí pár největších tváří)."""
        min_skore = float(self.detektor.m.get("skore", 0.7))
        vysledek = []
        for f in self._sluc(self._detekce(img, max_strana), min_skore):
            w = float(f[2])
            lm = np.asarray(f[4:14], np.float32).reshape(5, 2)
            naklon = abs(np.degrees(np.arctan2(lm[1, 1] - lm[0, 1], lm[1, 0] - lm[0, 0])))
            overeno = float(f[14]) >= self.OVERIT_POD
            if not overeno or w < self.ZPRESNIT_POD or naklon >= self.NAROVNAT_OD:
                ok, g = self._druhy_pohled(img, f)
                overeno = overeno or ok
                if ok:
                    f = g
            t = {"box": tuple(float(v) for v in f[:4]), "skore": float(f[14]), "overeno": overeno, "_f": f,
                 "pohled": pohled(f)}
            if not bez_otisku and self.dopln_otisk(img, t, s_vyrezem).get("emb") is None:
                continue
            vysledek.append(t)
        return sorted(vysledek, key=lambda t: t["box"][0])

    def dopln_otisk(self, img, t, s_vyrezem=False):
        """Otisk tváře až když je potřeba. Nezarovnatelná tvář: emb = None.
        „_e_hotovo“ (z mezipaměti tváří fotky): otisk už se počítal – i když vyšel None, znovu se nepočítá."""
        if t.get("emb") is None and not (t.get("_e_hotovo") and not s_vyrezem):
            v = M.zarovnej(img, t["_f"])
            t["emb"] = self.rozpoznavac.otisk(v) if v is not None else None
            t["ostrost"] = ostrost(v) if v is not None else None
            t["_e_hotovo"] = True
            if s_vyrezem:
                t["vyrez"] = v
        return t

    def podpis(self):
        """Všechno, na čem závisí výsledek najdi() + otisky: modely (id, nastavení i soubor), verze OpenCV,
        zarovnání, konstanty detekce a kód. Jiný podpis = mezipaměť tváří fotky neplatí."""
        casti = []
        for m in (self.detektor.m, self.rozpoznavac.m):
            try:
                st = os.stat(M.soubor(m))
                stopa = [st.st_size, st.st_mtime_ns]
            except (OSError, KeyError, TypeError):
                stopa = None
            casti.append([m.get("id"), m.get("engine"), m.get("skore"), m.get("nms"), m.get("vstup"),
                          m.get("mean"), m.get("scale"), m.get("rgb"), stopa])
        data = [_KOD, cv2.__version__, M.ZAROVNANI, casti, list(self.MERITKA), self.OVERIT_POD,
                self.ZPRESNIT_POD, self.ZPRESNIT_CIL, self.NAROVNAT_OD]
        return hashlib.sha1(json.dumps(data, default=str).encode(), usedforsecurity=False).hexdigest()[:16]

    def diagnostika(self, img, max_strana=2000):
        """Pro export diagnostiky: co detektor viděl v jednotlivých měřítkách a co prošlo kontrolou."""
        kand = self._detekce(img, max_strana)
        min_skore = float(self.detektor.m.get("skore", 0.7))
        return {"kandidati": [{"box": [round(float(v), 1) for v in f[:4]], "skore": round(float(f[14]), 3),
                               "tvar_ok": bool(self._rozumna(f))} for f in kand],
                "vybrane": [{"box": [round(float(v), 1) for v in f[:4]], "skore": round(float(f[14]), 3),
                             "overeno": bool(float(f[14]) >= self.OVERIT_POD or self._overeno(img, f))}
                            for f in self._sluc(kand, min_skore)],
                "min_skore": min_skore, "velikost": list(img.shape[:2])}

    def otisk_vyrezu(self, vyrez):
        return self.rozpoznavac.otisk(vyrez)

    # ---- „šum“ (2.4.1): zátylky, logo, rozmazané hlavy mají otisk podobný otisku šedé plochy / rozmazaného šumu.
    # U modelů, kde se to od skutečných tváří spolehlivě odliší (změřeno na fotkách z hokeje), se takové nálezy
    # nerozpoznávají a nepovedené fotky v galerii osoby se nepoužijí („magnet“, který by přitahoval zátylky).
    SUM_PRAH = {"edgeface-base": 0.20}

    def sum_prah(self):
        return self.SUM_PRAH.get(getattr(self.rozpoznavac, "id", ""))

    def _sum_stred(self):
        if getattr(self, "_sum", None) is None:
            rng = np.random.default_rng(1)
            vzory = [np.full((112, 112, 3), 128, np.uint8),
                     cv2.GaussianBlur(rng.integers(0, 255, (112, 112, 3), dtype=np.uint8), (0, 0), 8),
                     np.full((112, 112, 3), (120, 150, 200), np.uint8),
                     cv2.GaussianBlur(rng.integers(60, 200, (112, 112, 3), dtype=np.uint8), (0, 0), 20)]
            st = np.stack([self.rozpoznavac.otisk(v) for v in vzory]).mean(0)
            self._sum = (st / (np.linalg.norm(st) + 1e-9)).astype(np.float32)
        return self._sum

    def je_sum(self, emb):
        """True = otisk spíš zátylku / loga / rozmazané plochy než tváře (jen u modelů se změřeným prahem)."""
        p = self.sum_prah()
        if p is None or emb is None or len(emb) != len(self._sum_stred()):
            return False
        return float(np.asarray(emb, np.float32) @ self._sum_stred()) >= p


# ------------------------------------------------------------------ je tvář vhodná k učení?
# Profil, helma z boku nebo maličká tvář: jméno do popisku ano, ale jako „takhle vypadá X“ se neuloží
# (jinak by se z hráče stal magnet na všechny helmy z boku).
MAX_NATOCENI = 0.40        # nos mimo střed mezi očima (v násobcích vzdálenosti očí); zepředu ~0–0.2, ze 3/4 ~0.3, profil > 0.5
MIN_OCI = 0.24             # vzdálenost očí / šířka rámečku tváře; zepředu ~0.35–0.45, z boku < 0.2
MIN_SIRKA = 36             # px v původní fotce


def pohled(f):
    """(natočení, oči/šířka) z bodů YuNet (f[4:14]: pravé oko, levé oko, nos, koutky úst)."""
    try:
        lm = np.asarray(f[4:14], np.float32).reshape(5, 2)
        w = max(1.0, float(f[2]))
        d = float(np.linalg.norm(lm[1] - lm[0]))
        if d < 1e-3:
            return 9.0, 0.0
        stred = (lm[0] + lm[1]) / 2
        osa = (lm[1] - lm[0]) / d                            # směr očí (i u nakloněné hlavy)
        natoceni = abs(float(np.dot(lm[2] - stred, osa))) / d
        return round(natoceni, 3), round(d / w, 3)
    except Exception:
        return 0.0, 1.0


def proc_neucit(natoceni=None, oci=None, sirka=None):
    """Důvod, proč se z tváře neučit ('profil' / 'mala'), nebo ''."""
    if natoceni is not None and (natoceni > MAX_NATOCENI or (oci is not None and oci < MIN_OCI)):
        return "profil"
    if sirka is not None and sirka < MIN_SIRKA:
        return "mala"
    return ""


def ostrost(vyrez):
    """Ostrost tváře ze zarovnaného výřezu 112×112 (kresba detailů vůči kontrastu tváře). Změřeno na hokeji:
    rozmazaní diváci za hráči do ~0,13, ostří hráči většinou víc."""
    g = cv2.cvtColor(vyrez, cv2.COLOR_BGR2GRAY)[16:104, 16:96].astype(np.float32)
    lap = cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 0.8), cv2.CV_32F)
    return round(float(lap.std() / (g.std() + 4.0)), 4)


def podobnost(emb, galerie):
    """Kosinová podobnost vůči galerii (matice N×D).
    Při málo fotkách rozhoduje nejlepší shoda, při více fotkách průměr 2–3 nejlepších
    (jedna nepovedená nebo cizí fotka v galerii tak výsledek nezkazí)."""
    if galerie is None or len(galerie) == 0:
        return -1.0
    if galerie.shape[1] != emb.shape[0]:
        return -1.0
    sims = np.sort(galerie @ emb)
    k = 1 if len(sims) < 4 else (2 if len(sims) < 8 else 3)
    return float(np.mean(sims[-k:]))
