"""Kolayat khasra map – local server.

Serves the map app and village parcel data, and proxies *live* parcel details from the public
BhuNaksha Rajasthan viewer when the user taps a parcel. Live details (which can include the recorded
owner line) are passed straight to the browser and are never written to disk or logged.

Run:   python server.py              -> http://localhost:8000
       python server.py --lan        -> also reachable from your phone on the same Wi-Fi (HTTPS, self-signed)

Hosting (e.g. Railway): set PORT (done by Railway), APP_USER + APP_PASSWORD (turns on password protection)
and DATA_DIR (a persistent volume path) so saved alignments survive redeploys.
"""
import argparse, base64, hmac, json, os, ssl, subprocess, sys, time, threading, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import requests, certifi

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
BN = "https://bhunaksha.rajasthan.gov.in/Viewmap/"
SESSION = requests.Session(); SESSION.verify = certifi.where()
SESSION.headers["User-Agent"] = "Mozilla/5.0 (khasra-map; personal use; low volume)"
VILLAGES = {v["id"]: v for v in json.load(open(os.path.join(WEB, "data", "villages.json"), encoding="utf-8"))}
_last = [0.0]; _lock = threading.Lock()
APP_USER, APP_PASSWORD = os.environ.get("APP_USER", ""), os.environ.get("APP_PASSWORD", "")
RELAY_URL, RELAY_KEY = os.environ.get("RELAY_URL", ""), os.environ.get("RELAY_KEY", "")
ALIGN_DIR = os.path.join(os.environ.get("DATA_DIR") or os.path.join(WEB, "data"), "align")


def bn_get(path, **params):
    with _lock:                                   # be gentle with the government server: >= 1 s between calls
        wait = 1.0 - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
    if RELAY_URL and path == "ScalarDatahandler":   # hosted outside India: go through the Indian relay (BhuNaksha geo-blocks)
        r = SESSION.get(RELAY_URL, params=dict(levels=params["levels"], plotno=params["plotno"]),
                        headers={"x-relay-key": RELAY_KEY}, timeout=30)
        r.raise_for_status(); return r.json()
    for attempt in range(2):                       # BhuNaksha needs a viewer session (cookies); (re)open it when missing/expired
        if attempt or "JSESSIONID" not in SESSION.cookies:
            SESSION.get(BN, timeout=15)
        r = SESSION.get(BN + path, params=params, timeout=15, allow_redirects=False,
                        headers={"Referer": BN, "X-Requested-With": "XMLHttpRequest"})
        if r.status_code == 200 and r.text.lstrip().startswith("{"): return r.json()
    raise RuntimeError(f"BhuNaksha answered {r.status_code} without data")


def plot_details(vid, khasra):
    v = VILLAGES[vid]
    d = bn_get("ScalarDatahandler", OP="5", state="08", levels=v["levels"], plotno=khasra)
    if not d or d.get("has_data") != "Y":
        return dict(found=False)
    fields, lines = {}, []
    for l in (d.get("info") or "").split("\n"):
        l = l.strip()
        if not l: continue
        if ":" in l and len(l.split(":", 1)[0]) < 25: k, val = l.split(":", 1); fields[k.strip()] = val.strip()
        else: lines.append(l)
    nakal = f"{BN}08/plotreportRJ.jsp?state=08&giscode={v['gisCode']}&plotno={urllib.parse.quote(khasra)}"
    return dict(found=True, khasra=d.get("plotNo"), fields=fields, record_lines=lines, nakal=nakal)


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=WEB, **k)

    def log_message(self, fmt, *args):            # never log query strings (khasra lookups)
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    def authorised(self):
        """HTTP Basic auth when APP_USER/APP_PASSWORD are set (always set them when hosting publicly)."""
        if not APP_PASSWORD: return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                u, _, p = base64.b64decode(h[6:]).decode("utf-8").partition(":")
                if hmac.compare_digest(u, APP_USER) and hmac.compare_digest(p, APP_PASSWORD): return True
            except Exception: pass
        self.send_response(401); self.send_header("WWW-Authenticate", 'Basic realm="Kolayat Khasra Map", charset="UTF-8"')
        self.send_header("Content-Length", "0"); self.end_headers(); return False

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/health":                       # unauthenticated health check for the host
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok"); return
        if not self.authorised(): return
        if u.path.startswith("/data/align/"):        # saved alignments live in ALIGN_DIR (persistent volume when hosted)
            f = os.path.join(ALIGN_DIR, os.path.basename(u.path))
            if not (f.endswith(".json") and os.path.isfile(f)): self.send_error(404); return
            b = open(f, "rb").read(); self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path == "/api/plot":
            q = urllib.parse.parse_qs(u.query)
            try:
                out = plot_details(q["village"][0], q["khasra"][0]); code = 200
            except KeyError:
                out, code = dict(error="unknown village or missing khasra"), 400
            except Exception as e:
                out, code = dict(error="BhuNaksha not reachable: " + type(e).__name__), 502
            b = json.dumps(out, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b); return
        return super().do_GET()

    def do_POST(self):
        """Save a manual alignment correction for a village: {village, dx, dy, rot, scale} (metres / degrees / factor)."""
        if not self.authorised(): return
        if urllib.parse.urlparse(self.path).path != "/api/align":
            self.send_error(404); return
        try:
            n = int(self.headers.get("Content-Length", "0")); d = json.loads(self.rfile.read(min(n, 10000)))
            vid = d["village"]
            if vid not in VILLAGES: raise KeyError
            rec = {k: float(d[k]) for k in ("dx", "dy", "rot", "scale")}
            rec["pins"] = [[float(v) for v in p[:4]] for p in d.get("pins", [])[:300]]   # [raw_x, raw_y, true_x, true_y] metres
            rec["saved"] = time.strftime("%Y-%m-%d %H:%M"); rec["note"] = str(d.get("note", ""))[:200]
            os.makedirs(ALIGN_DIR, exist_ok=True)
            json.dump(rec, open(os.path.join(ALIGN_DIR, f"{vid}.json"), "w"))
            b = b'{"ok":true}'; code = 200
        except Exception:
            b = b'{"ok":false}'; code = 400
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def end_headers(self):
        if self.path.startswith("/data/"): self.send_header("Cache-Control", "no-store")
        super().end_headers()


def ensure_cert():
    crt, key = os.path.join(HERE, ".cert.pem"), os.path.join(HERE, ".key.pem")
    if not os.path.exists(crt):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt,
                        "-days", "365", "-subj", "/CN=khasra-map.local"], check=True, capture_output=True)
    return crt, key


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--lan", action="store_true"); ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    hosted = "PORT" in os.environ                 # Railway / other hosts provide PORT and terminate HTTPS themselves
    port = int(os.environ["PORT"]) if hosted else a.port
    host = "0.0.0.0" if (a.lan or hosted) else "127.0.0.1"
    if hosted and not APP_PASSWORD:
        print("WARNING: running hosted without APP_USER/APP_PASSWORD – the map and live records are open to anyone.", flush=True)
    srv = ThreadingHTTPServer((host, port), H)
    if a.lan:   # phones only allow GPS on https pages
        crt, key = ensure_cert(); ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(crt, key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        import socket
        ip = socket.gethostbyname(socket.gethostname())
        print(f"Open on this computer: https://localhost:{a.port}\nOpen on your phone (same Wi-Fi): https://{ip}:{a.port}\n"
              "(Your phone will warn about the self-signed certificate – choose 'Advanced' → 'Proceed'.)")
    elif hosted:
        print(f"Serving on port {port} (password protection {'ON' if APP_PASSWORD else 'OFF'})", flush=True)
    else:
        print(f"Open: http://localhost:{a.port}")
    srv.serve_forever()
