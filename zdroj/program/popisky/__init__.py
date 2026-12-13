"""Popisky – automatické popisky fotek."""
import os

# Ochrana před „dekompresní bombou“: obrázek s absurdními rozměry by vyčerpal paměť.
# 2^28 px = 268 MPx (Nikon Z8 má 45 MPx). Musí se nastavit dřív, než se poprvé načte OpenCV.
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(2 ** 28))
