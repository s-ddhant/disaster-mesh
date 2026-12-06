from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from gateway.incidents import assign, cluster, load_teams
from gateway.store import Store
from protocol import codebook as cb
from protocol.codebook import INJURY, PRIORITY
from protocol.describe import describe
from protocol.frame import FrameError, decode

ROOT = Path(__file__).resolve().parent.parent

app = FastAPI(title="Disaster Mesh Gateway")
store = Store()

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


@app.post("/frame")
async def receive_frame(request: Request):
    frame = await request.body()
    try:
        fields = decode(frame)
    except FrameError as e:
        raise HTTPException(status_code=400, detail=str(e))
    accepted = store.add(fields, frame)
    return {"accepted": accepted, "duplicate": not accepted, "bytes": len(frame)}


@app.get("/codebook")
def codebook():
    return {
        "injury": [label for label, _ in cb.INJURY],
        "injury_priority": [priority for _, priority in cb.INJURY],
        "priority": cb.PRIORITY,
        "mobility": cb.MOBILITY,
        "people": cb.PEOPLE,
        "hazard": cb.HAZARD,
        "needs": cb.NEEDS,
    }


@app.get("/messages")
def messages():
    return [{**m, "priority_label": PRIORITY[m["priority"]], "brief": describe(m)}
            for m in store.queue()]


@app.get("/victims.geojson")
def victims_geojson():
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [m["lon"], m["lat"]]},
                "properties": {
                    "priority": PRIORITY[m["priority"]],
                    "injury": INJURY[m["injury"]][0],
                    "brief": describe(m),
                    "device": m["device"],
                },
            }
            for m in store.queue()
        ],
    }


@app.get("/incidents")
def incidents():
    found = cluster(store.queue())
    teams = load_teams()
    return {"incidents": found, "teams": teams, "assignments": assign(found, teams)}


@app.get("/dashboard")
def dashboard():
    return FileResponse(ROOT / "gateway" / "dashboard.html")


app.mount("/", StaticFiles(directory=ROOT / "phone", html=True), name="phone")
