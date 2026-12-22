import cv2, numpy as np, subprocess, shutil
from conftest import N, DATA, osoba, akce
from popisky import server
from popisky.zpracovani import Popisovac
def test_vyskova_fotka_a_stitky_u_kraje():
    """2.6.2 – výšková fotka se v seznamu Kontroly ukáže celá; štítky jmen u kraje fotky nepřetečou ven
    a štítky lidí vedle sebe se nepřekrývají."""
    from playwright.sync_api import sync_playwright
    N.nastav_hodnotu("PRUVODCE_HOTOVO","ano"); N.nastav_hodnotu("NOVINKY_VIDENE",(N.PROGRAM/"verze.txt").read_text().strip())
    osoba("Barack Obama","Politici",DATA/"obama.jpg"); osoba("Maximilián Hrabě-Wolkenstein","Politici",DATA/"biden.jpg")
    a=akce("Senat",popisek="[[Na snímku %JMENA%.]]",format_jmena="{jmeno}",skupiny=["Politici"])
    img=cv2.imread(str(DATA/"two_people.jpg")); h,w=img.shape[:2]
    # výšková fotka jako z fotoaparátu: pixely na šířku + EXIF Orientation 6
    por=np.full((int(w*1.5),w,3),40,np.uint8); por[200:200+h]=img
    rot=cv2.rotate(por,cv2.ROTATE_90_COUNTERCLOCKWISE); cv2.imwrite(str(N.VSTUP/"vyska.jpg"),rot,[cv2.IMWRITE_JPEG_QUALITY,92])
    subprocess.run(["exiftool","-q","-overwrite_original","-Orientation#=6",str(N.VSTUP/"vyska.jpg")])
    # osoba u okraje
    kraj=np.full((h,w*2,3),40,np.uint8); kraj[:, -int(w*0.88):]=img[:, :int(w*0.88)]; cv2.imwrite(str(N.VSTUP/"kraj.jpg"),kraj)
    p=Popisovac(a,hlaseni=lambda *_:None,na_miste=True); z1=p.zpracuj(N.VSTUP/"vyska.jpg",znovu=True)["id"]; z2=p.zpracuj(N.VSTUP/"kraj.jpg",znovu=True)["id"]; p.zavri()
    srv,port=server.spust_server(0)
    with sync_playwright() as pw:
        b=pw.webkit.launch(); pg=b.new_page(viewport={"width":1280,"height":860})
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(800); pg.evaluate("document.documentElement.dataset.vzhled='tmavy'")
        pg.click("nav a[data-p='kontrola']"); pg.wait_for_timeout(500)
        pg.evaluate("KFILTR='vse'; nactiKontrolu&&nactiKontrolu()"); pg.wait_for_timeout(1500); assert pg.evaluate("getComputedStyle(document.querySelector('#kFotky .it .img')).backgroundSize") == "contain"
        pg.evaluate(f"kOtevri('{z1}')"); pg.wait_for_timeout(1500); 
        pg.evaluate(f"kOtevri('{z2}')"); pg.wait_for_timeout(1500); stitky = pg.evaluate("(()=>{const R=$(\"#kFoto\").getBoundingClientRect();return [...document.querySelectorAll(\"#kFoto .ram span\")].map(s=>{const r=s.getBoundingClientRect();return [Math.round(r.left-R.left),Math.round(R.right-r.right)]})})()")
        assert all(l >= 3 and r >= 3 for l, r in stitky), stitky
        assert pg.evaluate("""(()=>{const s=[...document.querySelectorAll('#kFoto .ram span')].map(x=>x.getBoundingClientRect());
            for(let i=0;i<s.length;i++)for(let j=0;j<i;j++){const a=s[i],b=s[j]; if(a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom)return false} return true})()""")
        b.close()
    srv.shutdown()
