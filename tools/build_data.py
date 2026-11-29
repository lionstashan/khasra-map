"""Convert traced parcels (BhuNaksha local coords) to WGS84 GeoJSON for the app, using the refined georeference.
Usage: python build_data.py WORKDIR id name_en name_hi accuracy_m [id name_en name_hi accuracy_m ...]
Writes web/data/{id}.geojson and web/data/villages.json. Stores khasra, traced area and label point only."""
import sys, os, json, numpy as np
from collections import defaultdict
from pyproj import Transformer
from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform as sh_transform
from shapely.validation import make_valid
work = sys.argv[1]; args = sys.argv[2:]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "data"); os.makedirs(OUT, exist_ok=True)
to_ll = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
index = []
for i in range(0, len(args), 4):
    vid, en, hi, acc = args[i:i + 4]
    g = json.load(open(f"{work}/{vid}_georef.json")); A, t, cL = np.array(g["A"]), np.array(g["t"]), np.array(g["cL"])
    meta = json.load(open(f"{work}/{vid}_meta.json"))["village"]
    rbf = None
    if g.get("warp"):                       # smooth local corrections (UTM metres) on top of the affine fit
        from scipy.interpolate import RBFInterpolator
        C = np.array(g["warp"]); rbf = RBFInterpolator(C[:, :2], C[:, 2:], kernel="thin_plate_spline", smoothing=g.get("warp_smoothing", len(C) * 2.0))
    def f(x, y, z=None):
        U = (np.c_[x, y] - cL) @ A.T + t
        if rbf is not None: U = U + rbf(U)
        lo, la = to_ll.transform(U[:, 0], U[:, 1]); return lo, la
    groups = defaultdict(list)
    for ft in json.load(open(f"{work}/{vid}_parcels_raw.geojson"))["features"]:
        k = ft["properties"]["khasra"]
        if k: groups[k].append(make_valid(shape(ft["geometry"])))
    feats = []
    for k, gs in groups.items():
        loc = unary_union(gs); area = loc.area * abs(np.linalg.det(A))     # local units -> m2 via affine
        geo = sh_transform(f, loc); rp = geo.representative_point()
        geo = geo.simplify(0.000004)                                           # ~0.4 m
        geo = sh_transform(lambda x, y, z=None: (np.round(x, 6), np.round(y, 6)), geo)
        feats.append(dict(type="Feature", geometry=mapping(geo),
                          properties=dict(khasra=k, area_m2=round(area), lat=round(rp.y, 6), lon=round(rp.x, 6))))
    json.dump(dict(type="FeatureCollection", features=feats), open(f"{OUT}/{vid}.geojson", "w"), ensure_ascii=False, separators=(",", ":"))
    b = unary_union([shape(x["geometry"]) for x in feats]).bounds
    index.append(dict(id=vid, name_en=en, name_hi=hi, gisCode=meta["gisCode"], levels=meta["levels"], file=f"{vid}.geojson",
                      accuracy_m=int(acc), method=g.get("method", "coarse boundary fit"), bounds=[b[1], b[0], b[3], b[2]], parcels=len(feats)))
    print(vid, len(feats), "khasras")
json.dump(index, open(f"{OUT}/villages.json", "w"), ensure_ascii=False, indent=1)
