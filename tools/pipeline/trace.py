"""Trace parcels from a BhuNaksha village map PNG and label each with its khasra (1 getPlotAtXY call per parcel).
Output: {name}_parcels_local.geojson in BhuNaksha local map coordinates. No owner data is fetched."""
import sys, json, time
sys.path.insert(0, "../pugal/hires/bn")
import numpy as np
from PIL import Image
from scipy import ndimage
from rasterio import features
from rasterio.transform import Affine
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from bn import post
Image.MAX_IMAGE_PIXELS = None
name = sys.argv[1]
m = json.load(open(f"{name}_meta.json")); x0, y0, x1, y1 = m["bbox"]; r = m["res"]; gc = m["village"]["gisCode"]
im = np.array(Image.open(f"{name}_map.png").convert("RGBA")).astype(int)
rgb, a = im[..., :3], im[..., 3]
# parcel fill = opaque, light, warm (BhuNaksha fill ~ (255,228,181)); lines/text are dark
fill = (a > 200) & (rgb.min(-1) > 150)
lab, n = ndimage.label(fill, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
sizes = ndimage.sum(fill, lab, range(1, n + 1))
keep = np.nonzero(sizes >= 40)[0] + 1          # >= 40 px (~250 m2); drops digit counters / slivers
print(name, "regions", n, "kept", len(keep), flush=True)
T = Affine(r, 0, x0, 0, -r, y1)                  # pixel -> local map coords
objs = ndimage.find_objects(lab)
done = {}
try: done = {f["properties"]["rid"]: f for f in json.load(open(f"{name}_parcels_raw.geojson"))["features"]}
except Exception: pass
feats = list(done.values())
for k, rid in enumerate(keep):
    if int(rid) in done: continue
    sl = objs[rid - 1]; sub = lab[sl] == rid
    dt = ndimage.distance_transform_edt(np.pad(sub, 1))[1:-1, 1:-1]
    iy, ix = np.unravel_index(np.argmax(dt), dt.shape)
    py, px = iy + sl[0].start, ix + sl[1].start
    lx, ly = T * (px + .5, py + .5)
    try:
        p = post("rest/MapInfo/getPlotAtXY", state="08", giscode=gc, x=lx, y=ly); kide = p.get("kide") if isinstance(p, dict) else None
    except Exception: kide = None
    sh = [shape(g) for g, v in features.shapes(sub.astype("uint8"), mask=sub,
                                                transform=T * Affine.translation(sl[1].start, sl[0].start))]
    poly = unary_union(sh)
    poly = poly.buffer(r * 0.6, join_style=2).buffer(0)           # close the 1-px line gap (half on each side)
    from shapely.geometry import Polygon, MultiPolygon
    poly = (Polygon(poly.exterior) if poly.geom_type == "Polygon" else MultiPolygon([Polygon(g.exterior) for g in poly.geoms]))
    poly = poly.simplify(r * 0.5)
    feats.append(dict(type="Feature", geometry=mapping(poly),
                      properties=dict(rid=int(rid), khasra=kide, px=[int(px), int(py)], area_m2_traced=round(poly.area))))
    if k % 50 == 0:
        json.dump(dict(type="FeatureCollection", features=feats), open(f"{name}_parcels_raw.geojson", "w"), ensure_ascii=False)
        print(k, "/", len(keep), kide, flush=True)
json.dump(dict(type="FeatureCollection", features=feats), open(f"{name}_parcels_raw.geojson", "w"), ensure_ascii=False)
nok = sum(1 for f in feats if f["properties"]["khasra"])
print("DONE", name, len(feats), "parcels;", nok, "with khasra;", len({f['properties']['khasra'] for f in feats if f['properties']['khasra']}), "unique khasras", flush=True)
