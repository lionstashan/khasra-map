"""Sample Bhuvan RJ_Vill village names on a regular grid (public WMS GetFeatureInfo)."""
import json, numpy as np, requests
from concurrent.futures import ThreadPoolExecutor
URL = "https://bhuvan-vec1.nrsc.gov.in/bhuvan/wms"; S = requests.Session()
def vill(p):
    lon, lat = p; d = 0.0003
    q = dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers="basemap:RJ_Vill", query_layers="basemap:RJ_Vill",
             srs="EPSG:4326", bbox=f"{lon-d},{lat-d},{lon+d},{lat+d}", width=3, height=3, x=1, y=1, info_format="application/json")
    for _ in range(3):
        try:
            f = S.get(URL, params=q, timeout=60).json()["features"]; return (f[0]["properties"]["NAME"], f[0]["properties"].get("VID")) if f else ("", "")
        except Exception: pass
    return ("?", "")
lons = np.arange(72.80, 73.02, 0.005); lats = np.arange(27.83, 28.10, 0.0045)
pts = [(round(x, 4), round(y, 4)) for y in lats for x in lons]
with ThreadPoolExecutor(4) as ex: res = list(ex.map(vill, pts))
out = [dict(lon=p[0], lat=p[1], v=r[0], vid=r[1]) for p, r in zip(pts, res)]
json.dump(out, open("bhuvan_grid.json", "w"), ensure_ascii=False)
from collections import Counter; print(len(out), Counter(o["v"] for o in out).most_common(25))
