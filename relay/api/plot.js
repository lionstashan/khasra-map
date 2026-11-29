// Indian relay for BhuNaksha (runs in Vercel Mumbai, region bom1).
// Only answers requests carrying the shared RELAY_KEY; fetches one parcel record and returns it unchanged.
// Nothing is stored or logged.
const BN = "https://bhunaksha.rajasthan.gov.in/Viewmap/ScalarDatahandler";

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
  try {
    const r = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0 (khasra-map relay; low volume)" }, signal: AbortSignal.timeout(20000) });
    const body = await r.text();
    res.status(r.ok ? 200 : 502).setHeader("Content-Type", "application/json; charset=utf-8").send(body);
  } catch (e) {
    res.status(502).json({ error: "BhuNaksha not reachable from relay: " + e.name });
  }
}
