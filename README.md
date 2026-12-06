# Disaster Mesh

AI-assisted disaster-resilient mesh network: victim's words -> on-phone language model -> 16-byte frame ->
priority-aware LoRa mesh (simulated) -> gateway -> incidents and recommended rescue teams.

- `protocol/` frame encoder/decoder, codebooks, CRC-16, triage rule, reconstruction template
- `nlp/` synthetic English/Hinglish/Hindi corpus, TF-IDF features, per-field logistic regressions,
  random-forest triage with a fail-safe threshold, export to `phone/model.json`
- `sim/` LoRa radio model and discrete-event mesh simulator (priority queue, 1% duty cycle, ACK/retry,
  self-repairing routing, store-carry-forward) and every experiment in the final report
- `gateway/` laptop rescue center (FastAPI): receives frames, drops duplicates, RED-first dashboard, GeoJSON,
  incident clustering (DBSCAN) and team assignment (Hungarian algorithm, teams in `gateway/teams.json`)
- `phone/` victim app (web page served by the gateway): type or speak, the model fills the form, packs the
  frame in JavaScript
- `results/` metrics JSON and graphs written by the two commands below
- `tests/` 31 tests: codec, bit flips, dedup, JS == Python (encoder and language model), labelling rules,
  airtime and ALOHA validation, duty cycle, priority, re-routing, store-carry-forward, clustering, assignment

Wire spec: `E:\AgentContext\disaster-mesh-wire-spec.md`

## Setup (once)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python gateway\make_cert.py      # HTTPS certificate, needed for phone GPS
```

## Run the tests

```powershell
python -m pytest -q
```

## Reproduce the results

```powershell
python -m nlp.train          # ~1 min: trains, writes phone/model.json and results/nlp_metrics.json
python -m sim.experiments    # ~40 s: writes results/sim_metrics.json and results/*.png
```

## Demo

1. Laptop: Settings -> Network & internet -> Mobile hotspot -> On. Note the network name and password.
2. Double-click `run-gateway.cmd` (allow Python through the Windows firewall on **private** networks when asked).
3. Laptop browser: `https://localhost:8443/dashboard` -> Advanced -> Proceed.
4. Each phone: join the hotspot, open Chrome at `https://192.168.137.1:8443` -> Advanced -> Proceed -> allow location.
5. Type or speak what happened (English, Hinglish or Hindi), press "Fill the form from my words", check the
   menus, press SEND SOS. The report appears on the dashboard, RED first, grouped into an incident with a
   recommended team.

If GPS is refused, the page falls back to an editable demo location.

## Endpoints

| Path | What |
|---|---|
| `POST /frame` | 16 raw bytes in; 400 if damaged |
| `GET /messages` | decoded queue, RED first then oldest |
| `GET /victims.geojson` | map points for God's Eye View |
| `GET /codebook` | dropdown lists for the phone |
| `GET /incidents` | reports grouped into incidents, plus recommended team assignment |
| `GET /dashboard` | rescue-center screen |
| `GET /` | phone app |
