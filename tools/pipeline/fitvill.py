"""Coarse georeference of a BhuNaksha village sheet: similarity transform (scale, rotation, shift) maximising
agreement between the sheet's village area and Bhuvan RJ_Vill grid samples. Writes {name}_georef_coarse.json.
Transform: U (UTM 43N) = s * R(th) @ (L - cL) + cU + d   (L = local sheet coords)."""
import sys, json, numpy as np
from PIL import Image
from scipy import ndimage
from pyproj import Transformer
Image.MAX_IMAGE_PIXELS = None
name, bname = sys.argv[1], sys.argv[2]
m = json.load(open(f"{name}_meta.json")); x0, y0, x1, y1 = m["bbox"]; r = m["res"]
a = np.array(Image.open(f"{name}_map.png").convert("RGBA"))
mask = ndimage.binary_closing(a[..., 3] > 0, iterations=3); H, W = mask.shape
tr = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
G = [g for g in json.load(open("bhuvan_grid.json")) if g["v"] != "?"]
P = np.array([tr.transform(g["lon"], g["lat"]) for g in G]); lab = np.array([g["v"] == bname for g in G])
cU = P[lab].mean(0)
rr, cc = np.nonzero(mask); cL = np.array([x0 + cc.mean() * r, y1 - rr.mean() * r])
def inside(L):
    c = ((L[:, 0] - x0) / r).astype(int); rw = ((y1 - L[:, 1]) / r).astype(int)
    ok = (c >= 0) & (c < W) & (rw >= 0) & (rw < H); o = np.zeros(len(L), bool); o[ok] = mask[rw[ok], c[ok]]; return o
def to_local(s, th, d): R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]); return ((P - cU - d) @ R) / s + cL
def score(s, th, dx, dy):
    p = inside(to_local(s, th, np.array([dx, dy])))
    return 0.5 * ((p & lab).sum() / lab.sum() + (~p & ~lab).sum() / (~lab).sum())
best = (0, None)
for s in np.arange(0.80, 1.201, 0.02):
    for thd in np.arange(-10, 10.01, 1.0):
        for dx in np.arange(-3000, 3001, 150):
            for dy in np.arange(-3000, 3001, 150):
                v = score(s, np.radians(thd), dx, dy)
                if v > best[0]: best = (v, (s, thd, dx, dy))
for step in [(0.01, 0.5, 50), (0.004, 0.2, 15)]:
    s0, t0, a0, b0 = best[1]
    for s in np.arange(s0 - 2 * step[0], s0 + 2.01 * step[0], step[0]):
        for thd in np.arange(t0 - 2 * step[1], t0 + 2.01 * step[1], step[1]):
            for dx in np.arange(a0 - 3 * step[2], a0 + 3.01 * step[2], step[2]):
                for dy in np.arange(b0 - 3 * step[2], b0 + 3.01 * step[2], step[2]):
                    v = score(s, np.radians(thd), dx, dy)
                    if v > best[0]: best = (v, (s, thd, dx, dy))
s, thd, dx, dy = map(float, best[1])
print(name, "agreement %.3f scale %.3f rot %.2f dx %.0f dy %.0f" % (best[0], s, thd, dx, dy))
json.dump(dict(scale=s, rot_deg=thd, dx=dx, dy=dy, cU=cU.tolist(), cL=cL.tolist(), agreement=float(best[0])), open(f"{name}_georef_coarse.json", "w"))
