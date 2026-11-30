// Indian relay for BhuNaksha (runs in Vercel Mumbai, region bom1).
// Only answers requests carrying the shared RELAY_KEY; fetches one parcel record and returns it unchanged.
// Nothing is stored or logged.
const BN = "https://bhunaksha.rajasthan.gov.in/Viewmap/ScalarDatahandler";
const VIEWER = "https://bhunaksha.rajasthan.gov.in/Viewmap/";

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  const key = req.headers["x-relay-key"] || "";
  if (!process.env.RELAY_KEY || key !== process.env.RELAY_KEY) return res.status(401).json({ error: "unauthorised" });
  const { levels, plotno } = req.query;
  if (!levels || !plotno || !/^[0-9,]+$/.test(levels) || plotno.length > 40) return res.status(400).json({ error: "bad request" });
  if (req.query.probe) {                                   // connectivity test
    const t = Date.now();
    try { const r = await fetch("https://bhunaksha.rajasthan.gov.in/Viewmap/", { signal: AbortSignal.timeout(10000) });
          return res.json({ reachable: true, status: r.status, ms: Date.now() - t, region: process.env.VERCEL_REGION }); }
    catch (e) { return res.json({ reachable: false, error: String(e.name), ms: Date.now() - t, region: process.env.VERCEL_REGION }); }
  }
  const url = `${BN}?OP=5&state=08&levels=${encodeURIComponent(levels)}&plotno=${encodeURIComponent(plotno)}`;
  const UA = "Mozilla/5.0 (khasra-map relay; low volume)";
  try {
    // BhuNaksha now needs a viewer session (JSESSIONID / bhu_token cookies) before it answers data requests.
    const home = await fetch(VIEWER, { headers: { "User-Agent": UA }, signal: AbortSignal.timeout(15000) });
    const cookie = (home.headers.getSetCookie ? home.headers.getSetCookie() : [home.headers.get("set-cookie") || ""])
      .map(c => c.split(";")[0]).filter(Boolean).join("; ");
    const r = await fetch(url, { headers: { "User-Agent": UA, "Cookie": cookie, "Referer": VIEWER, "X-Requested-With": "XMLHttpRequest" },
                                 redirect: "manual", signal: AbortSignal.timeout(20000) });
    const body = await r.text();
    const ok = r.status === 200 && body.trim().startsWith("{");
    if (!ok) return res.status(502).json({ error: `BhuNaksha answered ${r.status} without data` });
    res.status(200).setHeader("Content-Type", "application/json; charset=utf-8").send(body);
  } catch (e) {
    res.status(502).json({ error: "BhuNaksha not reachable from relay: " + e.name });
  }
}
