"""Hledání a rozpoznávání tváří – používá aktivní modely z registru (modely.py)."""
import cv2
import numpy as np

from . import modely as M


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

    def najdi(self, img, max_strana=2000, s_vyrezem=False):
        """Seznam tváří: dict(box=(x,y,w,h), skore, emb[, vyrez 112×112]) v souřadnicích img."""
        h, w = img.shape[:2]
        s = min(1.0, max_strana / max(h, w))
        male = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
        vysledek = []
        for f in self.detektor.detect(male):
            f = np.asarray(f, np.float32).copy()
            f[:14] /= s
            vyrez = M.zarovnej(img, f)
            if vyrez is None:
                continue
            t = {"box": tuple(float(v) for v in f[:4]), "skore": float(f[14]), "emb": self.rozpoznavac.otisk(vyrez)}
            if s_vyrezem:
                t["vyrez"] = vyrez
            vysledek.append(t)
        return vysledek

    def otisk_vyrezu(self, vyrez):
        return self.rozpoznavac.otisk(vyrez)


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
