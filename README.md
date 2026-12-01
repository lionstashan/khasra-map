# Khasra Map (Deh, Gangapura, Kotri – Kolayat; Jaleu Badi – Ratangarh)

A local web app that puts BhuNaksha village parcel maps for Kolayat tehsil on a satellite view. You can:
- search for a khasra number,
- see the parcel highlighted,
- open the official record (Nakal), and
- get Google Maps driving directions to the parcel.

## Start it

```bash
cd ~/kolayat-khasra-map
./run.sh            # on this computer: http://localhost:8000
./run.sh --lan      # also on your phone (same Wi-Fi): https://<computer-ip>:8000
```

The first run creates a Python environment and installs `requests` and `certifi`.

On the phone, accept the certificate warning ("Advanced" → "Proceed"). Phones only allow GPS on https pages.

## First thing to do for each village: align it

The BhuNaksha village maps have no real-world coordinates. The app starts with an automatic fit to the official village boundary, which can be **off by hundreds of metres to 2 km**.

To align a village:
1. Select the village and press **Align**. The parcels turn red and become see-through.
2. Move them onto the fields:
   - **Shift + drag** on a computer,
   - or use the arrow buttons (5–500 m steps),
   - plus rotate and scale.
3. Start by matching the village settlement (abadi), roads and canals. Then fine-tune on field boundaries.
4. Press **Save**. The correction is saved to `web/data/align/<village>.json` and used from then on for search, Navigate and "Where am I?".

## Using it
| Control | What it does |
|---|---|
| Village + **Khasra no.** → **Find** | Zooms to the parcel and highlights it. Suggestions appear as you type. |
| Tap a parcel | Shows the khasra, traced area and coordinates. |
| **🚗 Navigate** | Opens Google Maps driving directions to the parcel. |
| **Google satellite** | Opens the same spot in Google Maps satellite view. |
| **Live record** | Fetches area, khata and the record line from BhuNaksha **at that moment**. Nothing is saved or logged. Includes the official Nakal link. |
| **📍 Me / Where am I?** | Shows your GPS position and which khasra you are standing in. |

## Limits (read before using)
- **Not a legal demarcation.** Positions are approximate, even after aligning. For boundaries, get a Seema Gyan.
- **Traced area** is measured from the map image. The official area is in **Live record**.
- **Live record** comes from the public BhuNaksha viewer. Verify ownership on Apna Khata / with a certified jamabandi before relying on it.
- **No owner names are stored** in this app or its data files, and there is no name search, by design.
- **Satellite imagery** © Esri, Maxar, Earthstar Geographics. It is for viewing only.

## Adding villages (developer notes)
The pipeline scripts were run from a working folder:
1. `fetch_map.py`: download the BhuNaksha village map image.
2. `trace.py`: trace the parcels and label each with its khasra (one gentle lookup per parcel).
3. `fitvill.py`: coarse fit to the Bhuvan village boundary.
4. `tools/build_data.py`: write `web/data/<village>.geojson` and `villages.json`.

Kolayat has 87 villages on BhuNaksha, and none of them has real-world coordinates. Each village takes about 10–25 minutes to process, plus a few minutes to align by eye.

## Hosting on Railway
1. In Railway: **New Project → Deploy from GitHub repo** and choose this repository. The `railway.json` file sets the start command and a `/health` check.
2. **Variables** (set them in Railway, never in git):
   - `APP_USER` and `APP_PASSWORD`: turn on the browser login. **Always set these.** Without them the map and live records are open to anyone.
   - `DATA_DIR=/data`
3. **Volume:** add one mounted at `/data`, so alignments and pins you save online survive redeploys.
4. **Domain:** under Settings → Networking → *Generate Domain*. Railway provides HTTPS, so phone GPS works.

Alignments saved locally (`web/data/align/*.json`) can be committed to carry them to the hosted copy. On the hosted copy, saves go to the volume.

## Indian relay for live records (relay/)
BhuNaksha only accepts connections from India, and Railway has no Indian servers. `relay/` is a tiny Vercel function pinned to Mumbai (`bom1`). It fetches a single parcel record when the Railway app asks for one with the shared secret, and stores nothing.
- Deploy: `cd relay && vercel deploy --prod` (Vercel variable `RELAY_KEY`).
- Railway variables: `RELAY_URL=https://khasra-relay.vercel.app/api/plot` and `RELAY_KEY` (the same secret).
- Running locally from India needs no relay; leave `RELAY_URL` unset.
