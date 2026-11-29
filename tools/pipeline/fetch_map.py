"""Download a BhuNaksha village map (VILLAGE_MAP WMS, local coords) as a stitched PNG at RES map-units/px."""
import sys, json, io, time
sys.path.insert(0, "../pugal/hires/bn")
from bn import S, BASE
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
name, RES = sys.argv[1], float(sys.argv[2])
v = [o for o in json.load(open("../pugal/hires/bn/kolayat_villages.json")) if o["vcode"] == sys.argv[3]][0]
x0, y0, x1, y1 = v["xmin"] - 50, v["ymin"] - 50, v["xmax"] + 50, v["ymax"] + 50
W, H = int((x1 - x0) / RES), int((y1 - y0) / RES); TS = 2000
im = Image.new("RGBA", (W, H), (255, 255, 255, 0))
for ty in range(0, H, TS):
    for tx in range(0, W, TS):
        w, h = min(TS, W - tx), min(TS, H - ty)
        bx0, bx1 = x0 + tx * RES, x0 + (tx + w) * RES; by1 = y1 - ty * RES; by0 = by1 - h * RES
        p = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap", LAYERS="VILLAGE_MAP", STYLES="VILLAGE_MAP", TRANSPARENT="true",
                 state="08", gis_code=v["gisCode"], overlay_codes="", FORMAT="image/png", WIDTH=w, HEIGHT=h,
                 BBOX=f"{bx0},{by0},{bx1},{by1}", CRS="")
        for k in range(3):
            try:
                r = S.get(BASE + "WMS", params=p, timeout=120); t = Image.open(io.BytesIO(r.content)).convert("RGBA"); break
            except Exception as e: time.sleep(2); t = None
        if t: im.paste(t, (tx, ty))
        time.sleep(0.7)
im.save(f"{name}_map.png")
json.dump(dict(village=v, bbox=[x0, y0, x1, y1], res=RES, W=W, H=H), open(f"{name}_meta.json", "w"), ensure_ascii=False)
print(name, W, H)
